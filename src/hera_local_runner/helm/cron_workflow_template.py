"""A WorkflowTemplate subclass that also emits a scheduled CronWorkflow."""

from __future__ import annotations

from dataclasses import dataclass

from hera.workflows import CronWorkflow
from hera.workflows import WorkflowTemplate


@dataclass(kw_only=True)
class CronWorkflowTemplate(WorkflowTemplate):
    """A Hera WorkflowTemplate that serializes with its referencing CronWorkflow."""

    cron_workflow: CronWorkflow

    def __post_init__(self) -> None:
        super().__post_init__()
        self.kind = "WorkflowTemplate"

    def to_yaml(self) -> str:
        """Render this WorkflowTemplate and its CronWorkflow as separate YAML documents."""
        template_name = self.name
        template_ref = self.cron_workflow.workflow_template_ref
        reference_name = (
            template_ref.get("name") if isinstance(template_ref, dict) else getattr(template_ref, "name", None)
        )
        if not template_name or reference_name != template_name:
            raise ValueError(
                "cron_workflow.workflow_template_ref.name must match workflow_template.name "
                f"(expected {template_name!r}, got {reference_name!r})"
            )

        workflow_template_yaml = super().to_yaml().rstrip()
        cron_workflow_yaml = self.cron_workflow.to_yaml().lstrip()
        return f"{workflow_template_yaml}\n---\n{cron_workflow_yaml}"
