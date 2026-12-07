"""Run tasks one at a time in the current interpreter."""

from __future__ import annotations

import contextlib
import io
import os
import sys
import traceback
from pathlib import Path

from hera_extensions.local_runner.executors.base import ProcessOutcome
from hera_extensions.local_runner.executors.base import write_script


class InProcessExecutor:
    """Run tasks one at a time in the current interpreter, for fast tests and debugging.

    The source is written to `script.py` in the task directory so tracebacks and debuggers show real lines.
    This executor cannot cancel a running task or run tasks in parallel.
    It changes the process working directory and redirects `sys.stdout` while a task runs.
    """

    max_parallel: int | None = 1
    """Always 1: tasks run one at a time."""

    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        """Write `source` to `script.py` in `task_dir` and run it with `exec` in this interpreter.

        `sys.exit()` in the script sets the exit code.
        An uncaught exception gives exit code 1, with the traceback in stderr.
        """
        script = write_script(source, task_dir)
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
        """Do nothing: a task that runs in this interpreter cannot be stopped."""
        return None


def _exit_code(code: object, stderr: io.StringIO) -> int:
    """Convert a `SystemExit` code to a process exit code, as the interpreter does."""
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    stderr.write(f"{code}\n")
    return 1
