"""Own the run directory and collect task outputs."""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
from collections.abc import Callable
from collections.abc import Generator
from collections.abc import Iterable
from collections.abc import Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import BinaryIO
from typing import Literal

from hera_extensions.local_runner.artifacts import ArtifactLimits
from hera_extensions.local_runner.artifacts import ArtifactResult
from hera_extensions.local_runner.exceptions import LocalRunnerError
from hera_extensions.local_runner.spec import ArtifactSpec
from hera_extensions.local_runner.spec import OutputParameter
from hera_extensions.logging import logger

_STORE = ".artifacts"
_CHUNK_BYTES = 64 * 1024
_MAX_PARAMETER_BYTES = 256 * 1024

DownloadArtifact = Callable[[str, Path, Callable[[int], None]], None]


class WorkspaceError(LocalRunnerError):
    """A task's workspace files could not be collected, materialized, or cleared."""


@dataclass(slots=True)
class _Reservation:
    count: int = 0
    total_bytes: int = 0
    artifact_bytes: int = 0


class RunWorkspace:
    def __init__(self, root: Path, retained_root: Path | None, limits: ArtifactLimits | None) -> None:
        self.root = root
        self.retained_root = retained_root
        self._limits = limits
        self._lock = Lock()
        self._count = 0
        self._total_bytes = 0
        self._published: dict[Path, dict[str, Path]] = {}

    def prepare_container_task(self, task_dir: Path) -> None:
        """Create the bind source, rejecting paths or links outside the task area."""
        _directory(self.root, self._task_parts(task_dir), create=True)

    def publish(
        self,
        task_dir: Path,
        outputs: tuple[ArtifactSpec, ...],
        check: Callable[[], None],
        *,
        download: DownloadArtifact | None = None,
    ) -> tuple[ArtifactResult, ...]:
        """Copy every declared output, then make the complete producer batch available."""
        if not outputs:
            return ()
        stage = None
        destination = None
        reservation = _Reservation()
        snapshots: dict[str, Path] = {}
        results: list[ArtifactResult] = []
        try:
            for output in outputs:
                with _workspace_operation(f"output artifact {output.name!r} for task {task_dir}", check) as boundary:
                    boundary()
                    task_parts = self._task_parts(task_dir)
                    stored_name = str(len(results))
                    self._reserve(reservation)
                    if stage is None:
                        parent = _directory(self.root, (_STORE, *task_parts[:-1]), create=True)
                        destination = parent / task_parts[-1]
                        stage = Path(tempfile.mkdtemp(prefix=".stage-", dir=parent))
                    if output.path.startswith("/"):
                        if download is None:
                            raise WorkspaceError("absolute Docker artifact requires a container transfer")
                        download(output.path, stage / stored_name, lambda size: self._charge(reservation, size))
                        kind: Literal["file", "directory"] = "file"
                    else:
                        parts = _declared_parts(output.path)
                        source = _directory(self.root, (*task_parts, *parts[:-1])) / parts[-1]
                        kind = self._copy(source, stage / stored_name, reservation, boundary)
                    assert destination is not None
                    snapshot = destination / stored_name
                    snapshots[output.name] = snapshot
                    results.append(
                        ArtifactResult(
                            name=output.name,
                            relative_path=output.path,
                            kind=kind,
                            size_bytes=reservation.artifact_bytes,
                            path=snapshot if self.retained_root is not None else None,
                        )
                    )
            published = tuple(results)
            assert stage is not None and destination is not None
            with _workspace_operation(f"output artifacts {tuple(snapshots)!r} for task {task_dir}", check) as boundary:
                boundary()
                stage.rename(destination)
                stage = destination
                with self._lock:
                    self._published[task_dir] = snapshots
            return published
        except BaseException as primary:
            try:
                if stage is not None:
                    _rollback(primary, (stage,), _remove)
            finally:
                self._release(reservation)
            raise

    def materialize(
        self, task_dir: Path, inputs: tuple[tuple[ArtifactSpec, Path, str], ...], check: Callable[[], None]
    ) -> tuple[tuple[Path, str], ...]:
        """Copy relative inputs and return private file snapshots to stage inside the container."""
        if not inputs:
            return ()
        destinations: list[Path] = []
        parents: list[Path] = []
        container_inputs: list[tuple[Path, str]] = []
        reservation = _Reservation()
        try:
            for declaration, producer, name in inputs:
                with _workspace_operation(
                    f"input artifact {declaration.name!r} for task {task_dir} (from {producer}/{name})", check
                ) as boundary:
                    boundary()
                    with self._lock:
                        batch = self._published.get(producer)
                        snapshot = batch.get(name) if batch is not None else None
                    if snapshot is None:
                        raise WorkspaceError("producer output was not published")
                    _directory(self.root, snapshot.parent.relative_to(self.root).parts)
                    self._reserve(reservation)
                    if declaration.path.startswith("/"):
                        metadata = snapshot.lstat()
                        if _kind(snapshot, metadata) != "file":
                            raise WorkspaceError("absolute Docker input artifact requires a regular file")
                        self._charge(reservation, metadata.st_size)
                        boundary()
                        container_inputs.append((snapshot, declaration.path))
                        continue
                    task_parts = self._task_parts(task_dir)
                    parts = _declared_parts(declaration.path)
                    parent = _directory(self.root, (*task_parts, *parts[:-1]), create=True, created=parents)
                    self._copy(snapshot, parent / parts[-1], reservation, boundary, created=destinations)
                    boundary()
            return tuple(container_inputs)
        except BaseException as primary:
            try:
                _rollback(primary, reversed(destinations), _remove)
                _rollback(primary, reversed(parents), Path.rmdir)
            finally:
                self._release(reservation)
            raise

    def read_parameters(
        self, task_dir: Path, outputs: tuple[OutputParameter, ...], check: Callable[[], None]
    ) -> dict[str, str]:
        """Read the declared output files as Argo parameter text."""
        values: dict[str, str] = {}
        for output in outputs:
            with _workspace_operation(f"output parameter {output.name!r} for task {task_dir}", check) as boundary:
                boundary()
                task_parts = self._task_parts(task_dir)
                parts = _declared_parts(output.path)
                try:
                    source = _directory(self.root, (*task_parts, *parts[:-1])) / parts[-1]
                    metadata = source.lstat()
                    if _kind(source, metadata) != "file":
                        raise WorkspaceError(f"not a regular file: {source}")
                    if metadata.st_size > _MAX_PARAMETER_BYTES:
                        raise WorkspaceError(f"file exceeds the {_MAX_PARAMETER_BYTES} byte (256 KiB) limit")
                    with _open_source(source) as source_file:
                        data = source_file.read(_MAX_PARAMETER_BYTES + 1)
                except FileNotFoundError:
                    raise WorkspaceError(f"missing output file: {output.path}") from None
                if len(data) > _MAX_PARAMETER_BYTES:
                    raise WorkspaceError(f"file exceeds the {_MAX_PARAMETER_BYTES} byte (256 KiB) limit")
                try:
                    values[output.name] = data.decode("utf-8").removesuffix("\n")
                except UnicodeDecodeError:
                    raise WorkspaceError("file is not valid UTF-8") from None
                boundary()
        return values

    def clear_outputs(
        self,
        task_dir: Path,
        outputs: Sequence[ArtifactSpec] | Sequence[OutputParameter],
        check: Callable[[], None],
        *,
        kind: Literal["artifact", "parameter"] = "artifact",
    ) -> None:
        """Clear workspace outputs; absolute container files die with the previous attempt's container."""
        for output in outputs:
            if output.path.startswith("/"):
                continue
            with _workspace_operation(f"output {kind} {output.name!r} for task {task_dir}", check) as boundary:
                boundary()
                task_parts = self._task_parts(task_dir)
                parts = _declared_parts(output.path)
                try:
                    parent = _directory(self.root, (*task_parts, *parts[:-1]))
                except FileNotFoundError:
                    continue
                _remove(parent / parts[-1])
                boundary()

    def _task_parts(self, task_dir: Path) -> tuple[str, ...]:
        try:
            parts = task_dir.relative_to(self.root).parts
        except ValueError as error:
            raise WorkspaceError("task directory is outside the run workspace") from error
        if not parts or ".." in parts or parts[0].casefold() == _STORE:
            raise WorkspaceError("task directory is not inside the task area of the run workspace")
        return parts

    def _reserve(self, reservation: _Reservation) -> None:
        limits = self._limits
        if limits is None:
            raise WorkspaceError("artifact limits are required")
        with self._lock:
            if self._count >= limits.max_artifacts:
                raise WorkspaceError(f"max_artifacts limit of {limits.max_artifacts} exceeded")
            self._count += 1
            reservation.count += 1
            reservation.artifact_bytes = 0

    def _charge(self, reservation: _Reservation, size: int) -> None:
        limits = self._limits
        assert limits is not None  # A copy reserves its artifact count before charging bytes.
        with self._lock:
            if reservation.artifact_bytes + size > limits.max_artifact_bytes:
                raise WorkspaceError(f"max_artifact_bytes limit of {limits.max_artifact_bytes} exceeded")
            if self._total_bytes + size > limits.max_total_bytes:
                raise WorkspaceError(f"max_total_bytes limit of {limits.max_total_bytes} exceeded")
            self._total_bytes += size
            reservation.total_bytes += size
            reservation.artifact_bytes += size

    def _release(self, reservation: _Reservation) -> None:
        with self._lock:
            self._count -= reservation.count
            self._total_bytes -= reservation.total_bytes

    def _copy(
        self,
        source: Path,
        target: Path,
        reservation: _Reservation,
        check: Callable[[], None],
        *,
        created: list[Path] | None = None,
    ) -> Literal["file", "directory"]:
        check()
        if _kind(source, source.lstat()) == "file":
            self._copy_file(source, target, reservation, check, created)
            return "file"
        target.mkdir()
        if created is not None:
            created.append(target)
        stack = [(os.scandir(source), target)]
        try:
            while stack:
                entries, directory = stack[-1]
                entry = next(entries, None)
                if entry is None:
                    entries.close()
                    stack.pop()
                    continue
                check()
                child = Path(entry.path)
                destination = directory / entry.name
                if _kind(child, entry.stat(follow_symlinks=False)) == "directory":
                    destination.mkdir()
                    stack.append((os.scandir(child), destination))
                else:
                    self._copy_file(child, destination, reservation, check)
        finally:
            for entries, _ in stack:
                entries.close()
        return "directory"

    def _copy_file(
        self,
        source: Path,
        target: Path,
        reservation: _Reservation,
        check: Callable[[], None],
        created: list[Path] | None = None,
    ) -> None:
        with _open_source(source) as source_file, target.open("xb") as target_file:
            if created is not None:
                created.append(target)
            while True:
                check()
                chunk = source_file.read(_CHUNK_BYTES)
                if not chunk:
                    break
                self._charge(reservation, len(chunk))
                target_file.write(chunk)


def _declared_parts(path: str) -> tuple[str, ...]:
    relative = Path(path)
    if relative.anchor or not relative.parts or ".." in relative.parts or relative.as_posix() != path:
        raise WorkspaceError(f"declared path {path!r} is not a normalized relative path")
    return relative.parts


def _kind(path: Path, metadata: os.stat_result) -> Literal["file", "directory"]:
    if stat.S_ISLNK(metadata.st_mode) or getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise WorkspaceError(f"symlinks and reparse points are not supported: {path}")
    if stat.S_ISDIR(metadata.st_mode):
        return "directory"
    if stat.S_ISREG(metadata.st_mode):
        return "file"
    raise WorkspaceError(f"not a regular file or directory: {path}")


def _directory(root: Path, parts: tuple[str, ...], *, create: bool = False, created: list[Path] | None = None) -> Path:
    if _kind(root, root.lstat()) != "directory":
        raise WorkspaceError(f"not a directory: {root}")
    path = root
    for part in parts:
        path /= part
        try:
            metadata = path.lstat()
        except FileNotFoundError:
            if not create:
                raise
            try:
                path.mkdir()
            except FileExistsError:
                metadata = path.lstat()
            else:
                if created is not None:
                    created.append(path)
                continue
        if _kind(path, metadata) != "directory":
            raise WorkspaceError(f"not a directory: {path}")
    return path


def _open_source(path: Path) -> BinaryIO:
    # Use no-follow where available. Nonblocking open prevents a replaced FIFO from hanging this worker.
    flags = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, os.O_RDONLY | flags)
    try:
        if _kind(path, os.fstat(fd)) != "file":
            raise WorkspaceError(f"not a regular file: {path}")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def _remove(path: Path) -> None:
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return
    if stat.S_ISDIR(metadata.st_mode):
        shutil.rmtree(path)
    else:
        path.unlink()


def _rollback(primary: BaseException, paths: Iterable[Path], remove: Callable[[Path], None]) -> None:
    for path in paths:
        try:
            remove(path)
        except FileNotFoundError:
            pass
        except Exception as error:
            primary.add_note(f"could not remove partial artifact path {path}: {error}")


@contextmanager
def _workspace_operation(label: str, check: Callable[[], None]) -> Generator[Callable[[], None], None, None]:
    callback_error = None

    def boundary() -> None:
        nonlocal callback_error
        try:
            check()
        except BaseException as error:
            callback_error = error
            raise

    try:
        yield boundary
    except (OSError, WorkspaceError) as error:
        if callback_error is not None:
            if error is callback_error:
                raise
            callback_error.add_note(f"{label}: cleanup failed: {error}")
            raise callback_error from None
        raise WorkspaceError(f"{label}: {error}") from error


@contextmanager
def open_workspace(
    workdir: str | Path | None, entrypoint: str, limits: ArtifactLimits | None
) -> Generator[RunWorkspace, None, None]:
    """Create an isolated run root and remove it after use unless the caller supplied `workdir`."""
    if workdir is not None:
        base = Path(workdir)
        base.mkdir(parents=True, exist_ok=True)
        prefix = f"{entrypoint}-"
        if Path(prefix).name != prefix:
            raise ValueError("entrypoint must be a single path component")
        root = Path(tempfile.mkdtemp(prefix=prefix, dir=base.resolve()))
        yield RunWorkspace(root, base / root.name, limits)
        return

    root = Path(tempfile.mkdtemp(prefix="hera-local-"))
    primary = None
    try:
        root = root.resolve()
        yield RunWorkspace(root, None, limits)
    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            _remove(root)
        except Exception as error:
            message = f"could not remove temporary run workspace {root}: {error}"
            if primary is not None:
                primary.add_note(message)
            else:
                # A normal context exit may be returning a failed workflow result.
                logger.warning("%s", message)
