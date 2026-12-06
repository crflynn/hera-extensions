"""Exceptions raised before a workflow runs."""

from __future__ import annotations

from pydantic import BaseModel
from pydantic import ConfigDict


class Issue(BaseModel):
    """A problem that prevents a workflow from running locally.

    `str(issue)` returns `"<location>: <message>"`.
    """

    model_config = ConfigDict(frozen=True)

    location: str
    """Path to the field in Argo field names, for example `spec.templates[main].dag.tasks[looped].withItems`."""

    message: str
    """What is wrong."""

    def __str__(self) -> str:
        return f"{self.location}: {self.message}"


class LocalRunnerError(Exception):
    """Base class for errors raised by the local runner."""


class UnsupportedWorkflowError(LocalRunnerError):
    """The workflow uses features the local runner does not support, or it is invalid.

    No task has run when this is raised.

    Attributes:
        issues: Every issue found in the workflow.
    """

    def __init__(self, issues: list[Issue]) -> None:
        self.issues = issues
        lines = "\n".join(f"  - {issue}" for issue in issues)
        super().__init__(f"workflow cannot run locally ({len(issues)} issue(s)):\n{lines}")


class WorkflowArgumentError(LocalRunnerError):
    """A workflow argument names an undeclared parameter, or a parameter has no value.

    No task has run when this is raised.
    """
