"""The executor interface and helpers shared by executors."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pydantic import BaseModel
from pydantic import ConfigDict

SCRIPT_FILE = "script.py"


class ProcessOutcome(BaseModel):
    """Exit code and captured output of one task."""

    model_config = ConfigDict(frozen=True)

    exit_code: int
    """Exit code of the task's script."""

    stdout: str
    """Captured stdout."""

    stderr: str
    """Captured stderr."""
    timed_out: bool = False
    """Whether the executor stopped the task after its configured timeout."""


class Executor(Protocol):
    """Runs one task for `run()`.

    Pass an object that implements this protocol as `run(executor=...)` to control how tasks run.
    """

    max_parallel: int | None
    """The most tasks this executor can run at the same time, or `None` for no limit of its own.

    `run()` uses the smaller of this value and its own `max_parallel` argument.
    """

    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        """Run one task and return its exit code and output.

        The runner calls this from worker threads.
        If it raises an exception, the task gets the `Error` phase.

        Args:
            source: The script source with `{{...}}` values substituted.
            task_dir: The task's directory. The executor creates it if needed.
        """
        ...

    def cancel(self) -> None:
        """Stop running tasks and refuse to start new ones. Called when the run is interrupted."""
        ...


def write_script(source: str, task_dir: Path) -> Path:
    """Write `source` to `SCRIPT_FILE` in `task_dir`, creating the directory, and return the file path."""
    task_dir.mkdir(parents=True, exist_ok=True)
    script = task_dir / SCRIPT_FILE
    script.write_text(source, encoding="utf-8")
    return script
