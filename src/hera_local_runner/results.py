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
    """The task's script exited with code 0, or every task in the workflow or nested template succeeded."""

    FAILED = "Failed"
    """The task's script exited with a code other than 0, or a task in the workflow or nested template did not succeed.
    """

    ERROR = "Error"
    """The runner could not start the task."""

    OMITTED = "Omitted"
    """The task did not run because a dependency did not succeed, or because another task failed in a fail-fast DAG."""


class TaskResult(BaseModel):
    """Outcome of one DAG task or step.

    Instances are frozen.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    """Task or step name.

    Inside a nested DAG or Steps template, the names of the calling tasks and this one, joined with dots.
    """

    template: str
    """Name of the template that the task ran: a script, or a DAG or Steps template."""

    phase: Phase
    """Phase of the task."""

    inputs: dict[str, str] = Field(default_factory=dict)
    """Input values after substitution and defaults."""

    result: str | None = None
    """The task's `outputs.result`: stdout without the trailing newline. `None` unless the task succeeded."""

    stdout: str = ""
    """Captured stdout."""

    stderr: str = ""
    """Captured stderr."""

    exit_code: int | None = None
    """Exit code of the script, or `None` if it did not run."""

    message: str | None = None
    """Reason for a failure, error, or omission."""

    duration_seconds: float | None = None
    """Time from the start of the task to its end."""


class WorkflowResult(BaseModel):
    """Outcome of a local workflow run.

    Instances are frozen.
    """

    model_config = ConfigDict(frozen=True)

    phase: Phase
    """`Phase.SUCCEEDED` if every task succeeded, otherwise `Phase.FAILED`."""

    entrypoint: str
    """Name of the entrypoint template."""

    parameters: dict[str, str]
    """Workflow parameter values used for the run."""

    tasks: dict[str, TaskResult]
    """Result of each task or step, by name, with each task that runs a nested template before the tasks inside it."""

    warnings: tuple[str, ...] = ()
    """Differences between this run and an Argo run, such as the host Python used instead of a declared image."""

    run_dir: Path | None = None
    """Directory that holds the task files, or `None` when the run used a temporary directory."""

    @property
    def succeeded(self) -> bool:
        """Whether `phase` is `Phase.SUCCEEDED`."""
        return self.phase is Phase.SUCCEEDED

    @property
    def failed_tasks(self) -> list[TaskResult]:
        """The tasks whose phase is `Phase.FAILED` or `Phase.ERROR`."""
        return [task for task in self.tasks.values() if task.phase in (Phase.FAILED, Phase.ERROR)]
