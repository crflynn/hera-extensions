"""Exceptions raised before a workflow runs."""

from __future__ import annotations

from pydantic import BaseModel
from pydantic import ConfigDict


class Issue(BaseModel):
    """A problem found in a workflow spec.

    `location` is a path in Argo field names, for example `spec.templates[hello].script.env`.
    """

    model_config = ConfigDict(frozen=True)

    location: str
    message: str

    def __str__(self) -> str:
        return f"{self.location}: {self.message}"


class LocalRunnerError(Exception):
    """Base class for errors raised by the local runner."""


class UnsupportedWorkflowError(LocalRunnerError):
    """The workflow uses features the local runner does not support, or it is invalid."""

    def __init__(self, issues: list[Issue]) -> None:
        self.issues = issues
        lines = "\n".join(f"  - {issue}" for issue in issues)
        super().__init__(f"workflow cannot run locally ({len(issues)} issue(s)):\n{lines}")


class WorkflowArgumentError(LocalRunnerError):
    """Workflow arguments are missing, unknown, or cannot be bound to the entrypoint."""
