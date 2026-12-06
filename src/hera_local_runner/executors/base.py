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
    stdout: str
    stderr: str


class Executor(Protocol):
    """Runs one task. `max_parallel` is the most tasks the executor can run at the same time."""

    max_parallel: int | None

    def run(self, source: str, task_dir: Path) -> ProcessOutcome: ...

    def cancel(self) -> None: ...


def write_script(source: str, task_dir: Path) -> Path:
    """Write `source` to `SCRIPT_FILE` in `task_dir`, creating the directory, and return the file path."""
    task_dir.mkdir(parents=True, exist_ok=True)
    script = task_dir / SCRIPT_FILE
    script.write_text(source, encoding="utf-8")
    return script
