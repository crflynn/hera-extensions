"""Executors run one script template's source and capture its output.

The source is the program that Hera generates for Argo, with `{{...}}` values already substituted.
Both executors use the host Python interpreter, not the image declared by the template.
"""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import threading
import traceback
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel
from pydantic import ConfigDict

SCRIPT_FILE = "script.py"
_TERMINATE_GRACE_SECONDS = 5


class ProcessOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    exit_code: int
    stdout: str
    stderr: str


class Executor(Protocol):
    """Runs one task. `max_parallel` is the most tasks the executor can run at the same time."""

    max_parallel: int | None

    def run(self, source: str, task_dir: Path) -> ProcessOutcome: ...

    def cancel(self) -> None: ...


def _write_script(source: str, task_dir: Path) -> Path:
    task_dir.mkdir(parents=True, exist_ok=True)
    script = task_dir / SCRIPT_FILE
    script.write_text(source, encoding="utf-8")
    return script


class SubprocessExecutor:
    """Run each task in a new host Python process with the task directory as its working directory.

    The child process inherits the parent environment.
    `cancel()` terminates running processes and then kills those that do not exit.
    """

    max_parallel: int | None = None

    def __init__(self, python: str | os.PathLike[str] | None = None) -> None:
        self.python = os.fspath(python) if python is not None else sys.executable
        self._lock = threading.Lock()
        self._processes: set[subprocess.Popen[str]] = set()
        self._cancelled = False

    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        script = _write_script(source, task_dir)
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
        try:
            stdout, stderr = process.communicate()
        finally:
            with self._lock:
                self._processes.discard(process)
        return ProcessOutcome(exit_code=process.returncode, stdout=stdout, stderr=stderr)

    def cancel(self) -> None:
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


class InProcessExecutor:
    """Run tasks one at a time in the current interpreter, for fast tests and debugging.

    The source is written to `script.py` in the task directory so tracebacks and debuggers show real lines.
    This executor cannot cancel a running task or run tasks in parallel.
    It changes the process working directory and redirects `sys.stdout` while a task runs.
    """

    max_parallel: int | None = 1

    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        script = _write_script(source, task_dir)
        stdout, stderr = io.StringIO(), io.StringIO()
        exit_code = 0
        saved_path, saved_argv, saved_cwd = list(sys.path), list(sys.argv), os.getcwd()
        try:
            os.chdir(task_dir)
            sys.argv = [str(script)]
            sys.path.insert(0, str(task_dir))
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                try:
                    code = compile(source, str(script), "exec")
                    exec(code, {"__name__": "__main__", "__file__": str(script)})
                except SystemExit as exit_:
                    exit_code = _exit_code(exit_.code, stderr)
                except Exception:
                    traceback.print_exc()
                    exit_code = 1
        finally:
            os.chdir(saved_cwd)
            sys.argv = saved_argv
            sys.path[:] = saved_path
        return ProcessOutcome(exit_code=exit_code, stdout=stdout.getvalue(), stderr=stderr.getvalue())

    def cancel(self) -> None:
        return None


def _exit_code(code: object, stderr: io.StringIO) -> int:
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    print(code, file=stderr)
    return 1
