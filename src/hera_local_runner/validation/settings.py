"""Settings for offline Argo and Kubernetes validation."""

from pydantic import BaseModel
from pydantic import ConfigDict


class ValidationSettings(BaseModel):
    """Select which static Argo and Kubernetes check groups to run.

    All configurable check groups are enabled by default. These settings do
    not change the local runner's mandatory supported-feature checks.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    manifest: bool = True
    """Check Workflow manifest shape and required root fields."""

    metadata: bool = True
    """Check Argo Workflow-specific name limits and workflow-field names."""

    workflow: bool = True
    """Check workflow-level structure, entrypoint, and argument declarations."""

    references: bool = True
    """Check inline template names and references between templates."""

    arguments: bool = True
    """Check parameter declarations, values, defaults, and bindings."""

    variables: bool = True
    """Check variable delimiters and recognized Argo variable roots."""

    control_flow: bool = True
    """Check DAG dependencies, cycles, and Steps structure."""

    templates: bool = True
    """Check template-kind exclusivity and selected per-kind requirements."""

    artifacts: bool = True
    """Check input/output artifact and parameter structural constraints."""

    metrics: bool = True
    """Check static Prometheus metric names and required help text."""

    lint_mode: bool = True
    """Allow Workflow argument values that may be supplied at submission time."""
    kubernetes_metadata: bool = True
    """Check common Kubernetes ObjectMeta name, namespace, label, and annotation constraints."""
