"""Resource limits and result metadata for local artifacts."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field


class ArtifactLimits(BaseModel):
    """Per-run limits for published snapshots and materialized input copies.

    This does not limit disk writes by the workflow scripts themselves.
    """

    model_config = ConfigDict(frozen=True)

    max_artifacts: int = Field(gt=0, strict=True)
    """Maximum combined number of output snapshots and input copies."""

    max_artifact_bytes: int = Field(gt=0, strict=True)
    """Maximum content size of one file or directory artifact, in bytes."""

    max_total_bytes: int = Field(gt=0, strict=True)
    """Maximum combined content size of all snapshots and copies, in bytes."""


class ArtifactResult(BaseModel):
    """Metadata for a successfully published task output artifact."""

    model_config = ConfigDict(frozen=True)

    name: str
    """Declared artifact name."""

    relative_path: str
    """Declared source path: task-relative, or absolute inside a Docker task's container."""

    kind: Literal["file", "directory"]
    """Kind of artifact published."""

    size_bytes: int
    """Total size of the artifact's file contents, in bytes."""

    path: Path | None
    """Absolute path to the snapshot if the run used `workdir`; otherwise `None`."""
