"""Run one task in a container on a local Linux Docker daemon."""

from __future__ import annotations

import csv
import io
import json
import os
import selectors
import shutil
import signal
import subprocess
import time
from collections.abc import Callable
from collections.abc import Generator
from concurrent.futures import CancelledError
from contextlib import AbstractContextManager
from contextlib import contextmanager
from pathlib import Path
from pathlib import PurePosixPath
from threading import Event
from uuid import uuid4

from hera_extensions.local_runner._workspace import DownloadArtifact
from hera_extensions.local_runner._workspace import WorkspaceError
from hera_extensions.local_runner.exceptions import LocalRunnerError
from hera_extensions.local_runner.executors import _docker_archive
from hera_extensions.local_runner.executors.base import ProcessOutcome
from hera_extensions.logging import logger

_CONTROL_SECONDS = 5
_CREATE_SECONDS = 600
_POLL_SECONDS = 0.1
_CREATE_CLEANUP_SECONDS = 1
_ATTACH_STAGE = "start/attach"
_COPY_DIAGNOSTIC_BYTES = 16 * 1024
# The Docker CLI injects these from its config unless the invocation overrides them.
_PROXY_VARIABLES = tuple(
    name for key in ("HTTP_PROXY", "HTTPS_PROXY", "FTP_PROXY", "NO_PROXY", "ALL_PROXY") for name in (key, key.lower())
)
_PROXY_OVERRIDES = tuple(f"--env={name}" for name in _PROXY_VARIABLES)


class _TaskDeadlineExceeded(Exception):
    def __init__(self, stage: str) -> None:
        self.stage = stage
        self.output: tuple[bytes, bytes] = (b"", b"")


def _text(output: bytes) -> str:
    return output.decode("utf-8", errors="replace")


def _failure(stage: str, result: subprocess.CompletedProcess[bytes]) -> LocalRunnerError:
    detail = _text(result.stderr).strip() or f"Docker CLI exited with code {result.returncode}"
    return LocalRunnerError(f"Docker {stage} failed: {detail}")


def _stop_cli(process: subprocess.Popen[bytes]) -> tuple[bytes, bytes]:
    # SIGTERM from a start --attach client could be forwarded to the task. The
    # owned container is stopped separately by force-removing it on the daemon.
    try:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return process.communicate(timeout=1)
    except subprocess.TimeoutExpired as error:
        if process.stdout is not None:
            process.stdout.close()
        if process.stderr is not None:
            process.stderr.close()
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            logger.warning("Docker CLI process %s did not exit after SIGKILL", process.pid)
        return error.output or b"", error.stderr or b""
    except OSError as error:
        logger.warning("Could not stop Docker CLI process %s: %s", process.pid, error)
        return b"", b""


def _task_wait_time(stage: str, deadline: float | None, cancel_event: Event | None, stop_event: Event | None) -> float:
    if (cancel_event is not None and cancel_event.is_set()) or (stop_event is not None and stop_event.is_set()):
        raise CancelledError("workflow run cancelled")
    if deadline is None:
        return _POLL_SECONDS
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise _TaskDeadlineExceeded(stage)
    return min(_POLL_SECONDS, remaining)


def _call_cli(
    argv: tuple[str, ...],
    env: dict[str, str],
    stage: str,
    *,
    limit: float | None = _CONTROL_SECONDS,
    deadline: float | None = None,
    cancel_event: Event | None = None,
    stop_event: Event | None = None,
) -> subprocess.CompletedProcess[bytes]:
    control_deadline = time.monotonic() + limit if limit is not None else None

    def wait_time() -> float:
        wait = _task_wait_time(stage, deadline, cancel_event, stop_event)
        if control_deadline is not None:
            now = time.monotonic()
            if now >= control_deadline:
                assert limit is not None
                raise LocalRunnerError(f"Docker {stage} failed: Docker CLI did not finish within {limit:g}s")
            wait = min(wait, control_deadline - now)
        return wait

    wait_time()
    try:
        process = subprocess.Popen(
            argv,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except (OSError, ValueError) as error:
        raise LocalRunnerError(f"Docker {stage} failed: {error}") from error
    try:
        while True:
            try:
                stdout, stderr = process.communicate(timeout=wait_time())
                assert process.returncode is not None
                return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)
            except subprocess.TimeoutExpired:
                pass
    except _TaskDeadlineExceeded as error:
        error.output = _stop_cli(process)
        raise
    except OSError as error:
        _stop_cli(process)
        raise LocalRunnerError(f"Docker {stage} failed: {error}") from error
    except BaseException:
        _stop_cli(process)
        raise


class _ArchivePipe:
    """Pump Docker's archive pipe while draining only a bounded stderr diagnostic."""

    def __init__(
        self,
        process: subprocess.Popen[bytes],
        selector: selectors.BaseSelector,
        stage: str,
        task_wait: Callable[[], float],
    ) -> None:
        self._process = process
        self._selector = selector
        self._stage = stage
        self._task_wait = task_wait
        assert process.stderr is not None
        self._stderr_fd = process.stderr.fileno()
        self._stderr = bytearray()
        self._eof = False
        os.set_blocking(self._stderr_fd, False)
        selector.register(self._stderr_fd, selectors.EVENT_READ)
        if process.stdin is not None:
            fd = process.stdin.fileno()
            os.set_blocking(fd, False)
            selector.register(fd, selectors.EVENT_WRITE)
        if process.stdout is not None:
            fd = process.stdout.fileno()
            os.set_blocking(fd, False)
            selector.register(fd, selectors.EVENT_READ)

    def _wait(self, until: float) -> float:
        wait = self._task_wait()
        remaining = until - time.monotonic()
        if remaining <= 0:
            raise LocalRunnerError(f"Docker {self._stage} failed: no archive progress for {_CONTROL_SECONDS:g}s")
        return min(wait, remaining)

    def _ready(self, until: float) -> bool:
        ready = False
        for key, _ in self._selector.select(self._wait(until)):
            if key.fd != self._stderr_fd:
                ready = True
                continue
            try:
                chunk = os.read(key.fd, _COPY_DIAGNOSTIC_BYTES)
            except BlockingIOError:
                continue
            if chunk:
                self._stderr.extend(chunk[: _COPY_DIAGNOSTIC_BYTES - len(self._stderr)])
            else:
                self._selector.unregister(key.fd)
        return ready

    def read(self, size: int) -> bytes:
        if self._eof:
            return b""
        assert self._process.stdout is not None
        fd = self._process.stdout.fileno()
        until = time.monotonic() + _CONTROL_SECONDS
        while True:
            if self._ready(until):
                try:
                    chunk = os.read(fd, size)
                except BlockingIOError:
                    continue
                if not chunk:
                    self._eof = True
                    self._selector.unregister(fd)
                    # Prefer the CLI diagnostic to a truncated-archive error.
                    self.finish()
                return chunk

    def write(self, data: bytes) -> None:
        assert self._process.stdin is not None
        fd = self._process.stdin.fileno()
        pending = memoryview(data)
        until = time.monotonic() + _CONTROL_SECONDS
        while pending:
            if self._ready(until):
                try:
                    written = os.write(fd, pending)
                except BlockingIOError:
                    continue
                except BrokenPipeError:
                    self.finish()
                    raise
                pending = pending[written:]
                until = time.monotonic() + _CONTROL_SECONDS

    def finish(self) -> None:
        stdin = self._process.stdin
        if stdin is not None and not stdin.closed:
            self._selector.unregister(stdin.fileno())
            stdin.close()
        until = time.monotonic() + _CONTROL_SECONDS
        while self._selector.get_map():
            self._ready(until)
        while True:
            try:
                code = self._process.wait(timeout=self._wait(until))
                break
            except subprocess.TimeoutExpired:
                pass
        if code:
            raise _failure(self._stage, subprocess.CompletedProcess(self._process.args, code, b"", bytes(self._stderr)))


@contextmanager
def _archive_cli(
    argv: tuple[str, ...],
    env: dict[str, str],
    stage: str,
    task_wait: Callable[[], float],
    *,
    upload: bool = False,
) -> Generator[_ArchivePipe]:
    task_wait()
    process = None
    try:
        process = subprocess.Popen(
            argv,
            env=env,
            stdin=subprocess.PIPE if upload else subprocess.DEVNULL,
            stdout=subprocess.DEVNULL if upload else subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
            bufsize=0,
        )
        with selectors.DefaultSelector() as selector:
            stream = _ArchivePipe(process, selector, stage, task_wait)
            yield stream
            stream.finish()
    except (OSError, ValueError) as error:
        raise LocalRunnerError(f"Docker {stage} failed: {error}") from error
    finally:
        if process is not None:
            for pipe in (process.stdin, process.stdout, process.stderr):
                if pipe is not None:
                    pipe.close()
            # Do not let _stop_cli use communicate() to read unbounded archive bytes or stderr.
            process.stdin = process.stdout = process.stderr = None
            if process.returncode is None:
                _stop_cli(process)


def _workspace_mount(task_dir: Path) -> str:
    source = os.fspath(task_dir.absolute())
    if source != source.strip() or "\r" in source or "\n" in source:
        raise LocalRunnerError("Docker create failed: workspace path cannot contain line breaks or boundary whitespace")
    fields = io.StringIO()
    csv.writer(fields, lineterminator="").writerow(("type=bind", f"src={source}", "dst=/workspace"))
    return fields.getvalue()


class DockerRuntime:
    """Use the current Docker endpoint if it is a local Unix socket serving a Linux daemon."""

    def __init__(self) -> None:
        if os.name != "posix":
            raise LocalRunnerError("Docker preflight failed: a POSIX host is required")
        executable = shutil.which("docker")
        if executable is None:
            raise LocalRunnerError("Docker preflight failed: the docker CLI was not found on PATH")
        executable = os.path.abspath(executable)
        self._env = os.environ.copy()
        # Context inspection reads client configuration without connecting to the daemon.
        context = _call_cli(
            (executable, "context", "inspect", "--format={{.Endpoints.docker.Host}}"),
            self._env,
            "preflight (context)",
        )
        if context.returncode:
            raise _failure("preflight (context)", context)
        endpoint = _text(context.stdout).strip()
        if not endpoint.startswith("unix:///") or "\r" in endpoint or "\n" in endpoint:
            raise LocalRunnerError("Docker preflight failed: the selected Docker endpoint must be a local Unix socket")
        # Explicitly pin all subsequent commands to this endpoint, including cleanup.
        for key in ("DOCKER_CONTEXT", "DOCKER_HOST", "DOCKER_TLS", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"):
            self._env.pop(key, None)
        self._docker = (executable, f"--host={endpoint}")
        version = _call_cli((*self._docker, "version", "--format={{.Server.Os}}"), self._env, "preflight (version)")
        if version.returncode:
            raise _failure("preflight (version)", version)
        if version.stdout.strip() != b"linux":
            raise LocalRunnerError("Docker preflight failed: the selected Docker daemon must run Linux containers")
        self._create_env = {key: value for key, value in self._env.items() if key not in _PROXY_VARIABLES}

    def run(
        self,
        image: str,
        argv: tuple[str, ...],
        task_dir: Path,
        *,
        timeout_seconds: float | None,
        cancel_event: Event | None,
        stop_event: Event | None,
        file_inputs: tuple[tuple[Path, str], ...] = (),
        collect_outputs: Callable[[DownloadArtifact], None] | None = None,
    ) -> ProcessOutcome:
        """Run explicit argv, transferring opted-in files around execution."""
        deadline = time.monotonic() + timeout_seconds if timeout_seconds is not None else None
        name = f"hera-local-{uuid4().hex}"
        mount = _workspace_mount(task_dir)

        def copy(stage: str, *args: str, upload: bool = False) -> AbstractContextManager[_ArchivePipe]:
            return _archive_cli(
                (*self._docker, "cp", *args),
                self._env,
                stage,
                lambda: _task_wait_time(stage, deadline, cancel_event, stop_event),
                upload=upload,
            )

        def download(source: str, destination: Path, charge: Callable[[int], None]) -> None:
            try:
                # Without --follow-link, a final symlink is archived as a link and rejected.
                with copy(f"artifact download ({source!r})", f"{name}:{source}", "-") as stream:
                    _docker_archive.read_file(stream.read, PurePosixPath(source).name, destination, charge)
            except WorkspaceError:
                raise
            except LocalRunnerError as error:
                raise WorkspaceError(str(error)) from error

        # Bare --env removes proxy variables because the CLI environment also omits them.
        # The CLI still uses the user's Docker config and credential helpers to pull images.
        create_in_flight = True
        output = (b"", b"")
        try:
            created = _call_cli(
                (
                    *self._docker,
                    "create",
                    "--quiet",
                    "--pull=missing",
                    f"--name={name}",
                    "--network=none",
                    "--mount",
                    mount,
                    "--workdir=/workspace",
                    f"--user={os.getuid()}:{os.getgid()}",
                    "--cap-drop=ALL",
                    "--security-opt=no-new-privileges",
                    "--no-healthcheck",
                    f"--entrypoint={argv[0]}",
                    *_PROXY_OVERRIDES,
                    "--",
                    image,
                    *argv[1:],
                ),
                self._create_env,
                "create/pull",
                limit=_CREATE_SECONDS,
                deadline=deadline,
                cancel_event=cancel_event,
                stop_event=stop_event,
            )
            create_in_flight = False
            if created.returncode:
                raise _failure("create/pull", created)
            for source, target in file_inputs:
                path = PurePosixPath(target)
                # Stdin is unpacked into this already-existing directory; the member
                # names the exact file. Archive ownership matches the task's --user.
                with copy(
                    f"artifact upload ({target!r})", "--archive", "-", f"{name}:{path.parent}", upload=True
                ) as stream:
                    _docker_archive.write_file(stream.write, source, path.name)
            attached = _call_cli(
                (*self._docker, "start", "--attach", name),
                self._env,
                _ATTACH_STAGE,
                limit=None,
                deadline=deadline,
                cancel_event=cancel_event,
                stop_event=stop_event,
            )
            output = attached.stdout, attached.stderr
            inspected = _call_cli(
                (*self._docker, "container", "inspect", "--format={{json .State}}", name),
                self._env,
                "inspect",
                deadline=deadline,
                cancel_event=cancel_event,
                stop_event=stop_event,
            )
            if inspected.returncode:
                raise _failure("inspect", inspected)
            try:
                state = json.loads(inspected.stdout)
            except ValueError as error:
                raise LocalRunnerError("Docker inspect failed: could not decode the container state") from error
            if not isinstance(state, dict) or type(state.get("ExitCode")) is not int or "Status" not in state:
                raise LocalRunnerError("Docker inspect failed: invalid container state")
            if state.get("Error"):
                raise LocalRunnerError(f"Docker {_ATTACH_STAGE} failed: {state['Error']}")
            if state["Status"] != "exited" or attached.returncode != state["ExitCode"]:
                raise _failure(_ATTACH_STAGE, attached)
            if state["ExitCode"] == 0 and collect_outputs is not None:
                collect_outputs(download)
            return ProcessOutcome(exit_code=state["ExitCode"], stdout=_text(output[0]), stderr=_text(output[1]))
        except _TaskDeadlineExceeded as error:
            if error.stage == _ATTACH_STAGE:
                output = error.output
            return ProcessOutcome(exit_code=-1, stdout=_text(output[0]), stderr=_text(output[1]), timed_out=True)
        finally:
            self._remove(name, create_in_flight=create_in_flight)

    def _remove(self, name: str, *, create_in_flight: bool) -> None:
        # On interruption the server might still be creating the named container.
        # Briefly recheck if it wasn't found, but do not extend cleanup indefinitely.
        retry_until = time.monotonic() + _CREATE_CLEANUP_SECONDS
        while True:
            try:
                removed = _call_cli((*self._docker, "rm", "--force", "--volumes", name), self._env, "cleanup")
                if removed.returncode and b"no such container" not in removed.stderr.lower():
                    raise _failure("cleanup", removed)
            except LocalRunnerError as error:
                logger.warning("Could not remove runner container %s: %s", name, error)
                return
            if (not removed.returncode and removed.stdout.strip()) or not create_in_flight:
                return
            if time.monotonic() >= retry_until:
                return
            time.sleep(_POLL_SECONDS)
