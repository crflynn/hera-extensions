"""Result models returned by a local workflow run."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from hera_extensions.local_runner.artifacts import ArtifactResult


class Phase(StrEnum):
    """Terminal phase of a task or workflow, named after the matching Argo phases."""

    SUCCEEDED = "Succeeded"
    """The command and declared output collection succeeded, or the graph had no failed or errored tasks."""

    FAILED = "Failed"
    """The command exited nonzero or exceeded its deadline, or the graph contains a failed task."""

    ERROR = "Error"
    """The runner could not execute the task or collect its outputs, or the template contains an errored task."""

    SKIPPED = "Skipped"
    """The task did not run because its `when` condition did not match."""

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
    """Name of the Script, Container, DAG, or Steps template that the task ran."""

    phase: Phase
    """Phase of the task."""

    inputs: dict[str, str] = Field(default_factory=dict)
    """Input values after substitution and defaults."""

    output_parameters: dict[str, str] = Field(default_factory=dict)
    """Named output parameter text collected after successful execution."""

    output_artifacts: tuple[ArtifactResult, ...] = ()
    """Snapshots published after successful execution, in declaration order."""

    result: str | None = None
    """The task's `outputs.result`: stdout without the trailing newline. `None` unless the task succeeded."""

    stdout: str = ""
    """Captured stdout."""

    stderr: str = ""
    """Captured stderr."""

    exit_code: int | None = None
    """Exit code of the command, or `None` if it did not run."""

    message: str | None = None
    """Reason for a failure, error, skip, or omission."""

    duration_seconds: float | None = None
    """Time from the start of the task to its end."""


class WorkflowResult(BaseModel):
    """Outcome of a local workflow run.

    Instances are frozen.
    """

    model_config = ConfigDict(frozen=True)

    phase: Phase
    """The entrypoint or exit-handler template phase; `Error` remains distinct from `Failed`."""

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
