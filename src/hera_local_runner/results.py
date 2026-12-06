"""Result models returned by a local workflow run."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field


class Phase(StrEnum):
    """Terminal phase of a task or workflow, named after the matching Argo phases."""

    SUCCEEDED = "Succeeded"
    FAILED = "Failed"
    ERROR = "Error"
    OMITTED = "Omitted"


class TaskResult(BaseModel):
    """Outcome of one DAG task or step.

    `result` follows Argo's `outputs.result`: the task's stdout without the trailing newline.
    It is `None` when the task did not succeed.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    template: str
    phase: Phase
    inputs: dict[str, str] = Field(default_factory=dict)
    result: str | None = None
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    message: str | None = None
    duration_seconds: float | None = None


class WorkflowResult(BaseModel):
    """Outcome of a local workflow run."""

    model_config = ConfigDict(frozen=True)

    phase: Phase
    entrypoint: str
    parameters: dict[str, str]
    tasks: dict[str, TaskResult]
    warnings: tuple[str, ...] = ()
    run_dir: Path | None = None

    @property
    def succeeded(self) -> bool:
        return self.phase is Phase.SUCCEEDED

    @property
    def failed_tasks(self) -> list[TaskResult]:
        return [task for task in self.tasks.values() if task.phase in (Phase.FAILED, Phase.ERROR)]
