"""Findings returned by workflow validation."""

from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict


class Issue(BaseModel):
    """A finding from local runner, Argo, or Kubernetes validation.

    `str(issue)` returns `"<location>: <message>"`.
    """

    model_config = ConfigDict(frozen=True)

    source: Literal["local", "argo", "kubernetes"] = "local"
    """Source of the finding: local runner, Argo, or Kubernetes."""

    check: str = "local"
    """Stable check-group identifier within the finding's source."""

    location: str
    """Manifest field path, such as `spec.templates[main].dag.tasks[looped].withItems`."""
    message: str
    """What is wrong."""

    def __str__(self) -> str:
        return f"{self.location}: {self.message}"
