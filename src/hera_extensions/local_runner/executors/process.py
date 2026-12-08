"""Run each task in its own host Python process."""

from __future__ import annotations

import locale
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from hera_extensions.local_runner.executors.base import ProcessOutcome
from hera_extensions.local_runner.executors.base import write_script

_TERMINATE_GRACE_SECONDS = 5
_OUTPUT_DRAIN_SECONDS = 1
_CANCEL_POLL_SECONDS = 0.1


def _signal_process_tree(process: subprocess.Popen[str], *, kill: bool) -> None:
    """Signal the task process group on POSIX, or the direct child elsewhere."""
    try:
        if os.name == "posix":
            os.killpg(process.pid, 9 if kill else 15)
        elif kill:
            process.kill()
        else:
            process.terminate()
    except ProcessLookupError:
        pass


def _stop_process(process: subprocess.Popen[str]) -> tuple[str, str]:
    """Stop a task tree and drain captured output within bounded intervals."""
    _signal_process_tree(process, kill=False)
    try:
        stdout, stderr = process.communicate(timeout=_TERMINATE_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        _signal_process_tree(process, kill=True)
        try:
            stdout, stderr = process.communicate(timeout=_OUTPUT_DRAIN_SECONDS)
        except subprocess.TimeoutExpired as error:
            stdout = error.output or ""
            stderr = error.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode(locale.getpreferredencoding(False))
            if isinstance(stderr, bytes):
                stderr = stderr.decode(locale.getpreferredencoding(False))
            if process.stdout is not None:
                process.stdout.close()
            if process.stderr is not None:
                process.stderr.close()
    try:
        process.wait(timeout=_OUTPUT_DRAIN_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=_OUTPUT_DRAIN_SECONDS)
    return stdout, stderr


class SubprocessExecutor:
    """Run each task in a new host Python process with the task directory as its working directory.

    On POSIX, each task starts in its own process group so timeout and cancellation cleanup can stop
    its descendants. Other platforms stop only the direct child.

    Args:
        python: The Python interpreter to run tasks with. The default is `sys.executable`.
    """

    max_parallel: int | None = None
    """No limit of its own; `run(max_parallel=...)` sets the limit."""

    def __init__(self, python: str | os.PathLike[str] | None = None) -> None:
        self.python = os.fspath(python) if python is not None else sys.executable
        self._lock = threading.Lock()
        self._processes: set[subprocess.Popen[str]] = set()
        self._cancelled = False

    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        """Write `source` to `script.py` in `task_dir` and run it in a new process.

        After `cancel()`, this returns exit code -1 without starting a process.
        """
        return self._run(source, task_dir, timeout_seconds=None)

    def run_with_timeout(self, source: str, task_dir: Path, timeout_seconds: float) -> ProcessOutcome:
        """Run one script and terminate it if it exceeds `timeout_seconds`."""
        return self._run(source, task_dir, timeout_seconds=timeout_seconds)

    def _run(self, source: str, task_dir: Path, *, timeout_seconds: float | None) -> ProcessOutcome:
        script = write_script(source, task_dir)
        with self._lock:
            if self._cancelled:
                return ProcessOutcome(exit_code=-1, stdout="", stderr="cancelled before start")
            process = subprocess.Popen(
                [self.python, str(script)],
                cwd=task_dir,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                start_new_session=os.name == "posix",
            )
            self._processes.add(process)
        timeout_deadline = time.monotonic() + timeout_seconds if timeout_seconds is not None else None
        timed_out = False
        try:
            while True:
                with self._lock:
                    cancelled = self._cancelled
                if cancelled:
                    stdout, stderr = _stop_process(process)
                    break
                wait_seconds = _CANCEL_POLL_SECONDS
                if timeout_deadline is not None:
                    wait_seconds = min(timeout_deadline - time.monotonic(), _CANCEL_POLL_SECONDS)
                    if wait_seconds <= 0:
                        timed_out = True
                        stdout, stderr = _stop_process(process)
                        break
                try:
                    stdout, stderr = process.communicate(timeout=wait_seconds)
                    break
                except subprocess.TimeoutExpired:
                    pass
        finally:
            with self._lock:
                self._processes.discard(process)
        return ProcessOutcome(exit_code=process.returncode, stdout=stdout, stderr=stderr, timed_out=timed_out)

    def cancel(self) -> None:
        """Stop running processes and refuse to start new ones."""
        with self._lock:
            self._cancelled = True
            processes = tuple(self._processes)
        for process in processes:
            _signal_process_tree(process, kill=False)
