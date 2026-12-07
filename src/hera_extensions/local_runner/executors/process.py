"""Run each task in its own host Python process."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

from hera_extensions.local_runner.executors.base import ProcessOutcome
from hera_extensions.local_runner.executors.base import write_script

_TERMINATE_GRACE_SECONDS = 5


class SubprocessExecutor:
    """Run each task in a new host Python process with the task directory as its working directory.

    The child process inherits the parent environment, and its stdin is empty.
    `cancel()` terminates running processes, waits up to 5 seconds, and then kills those that are still running.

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
            )
            self._processes.add(process)
        timed_out = False
        try:
            try:
                stdout, stderr = process.communicate(timeout=timeout_seconds)
            except subprocess.TimeoutExpired:
                timed_out = True
                process.terminate()
                try:
                    stdout, stderr = process.communicate(timeout=_TERMINATE_GRACE_SECONDS)
                except subprocess.TimeoutExpired:
                    process.kill()
                    stdout, stderr = process.communicate()
        finally:
            with self._lock:
                self._processes.discard(process)
        return ProcessOutcome(exit_code=process.returncode, stdout=stdout, stderr=stderr, timed_out=timed_out)

    def cancel(self) -> None:
        """Terminate running processes and refuse to start new ones."""
        with self._lock:
            self._cancelled = True
            processes = list(self._processes)
        for process in processes:
            process.terminate()
        for process in processes:
            try:
                process.wait(timeout=_TERMINATE_GRACE_SECONDS)
            except subprocess.TimeoutExpired:
                process.kill()
