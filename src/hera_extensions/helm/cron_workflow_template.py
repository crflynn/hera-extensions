"""A CronWorkflow subclass that also emits its referenced WorkflowTemplate."""

from __future__ import annotations

from dataclasses import fields

from hera import _yaml
from hera.workflows import CronWorkflow
from hera.workflows import WorkflowTemplate
from hera.workflows.models.io.argoproj.workflow.v1alpha1 import WorkflowTemplateRef
from hera.workflows.models.io.k8s.apimachinery.pkg.apis.meta.v1 import ObjectMeta


class CronWorkflowTemplate(CronWorkflow):
    """A Hera CronWorkflow that also renders its referenced WorkflowTemplate."""

    def _build_workflow_template(self) -> WorkflowTemplate:
        workflow_template_kwargs = {
            field.name: getattr(self, field.name)
            for field in fields(WorkflowTemplate)
            if field.name not in {"status", "workflow_template_ref"}
        }
        workflow_template_kwargs["kind"] = "WorkflowTemplate"
        return WorkflowTemplate(**workflow_template_kwargs)

    def to_yaml(self) -> str:
        """Render the referenced WorkflowTemplate and this CronWorkflow as YAML documents."""
        template_name = self.name
        if not template_name:
            raise ValueError("name is required to render a WorkflowTemplate")

        workflow_template = self._build_workflow_template()
        template_field_names = {field.name for field in fields(WorkflowTemplate)}
        cron_field_names = {field.name for field in fields(CronWorkflow)} - template_field_names
        cron_metadata_fields = set(ObjectMeta.model_fields) | {"api_version", "kind"}
        cron_workflow_kwargs = {
            field.name: getattr(self, field.name)
            for field in fields(CronWorkflow)
            if field.name in cron_metadata_fields | cron_field_names
        }

        schedules = cron_workflow_kwargs.get("schedules")
        if schedules is not None and any(type(schedule) is not str for schedule in schedules):
            cron_workflow_kwargs["schedules"] = [str(schedule) for schedule in schedules]
        cron_workflow_kwargs["workflow_template_ref"] = WorkflowTemplateRef(name=template_name)
        cron_workflow_kwargs["kind"] = "CronWorkflow"
        cron_manifest = CronWorkflow(**cron_workflow_kwargs).to_dict()
        cron_spec = cron_manifest["spec"]
        # Hera can add workflow defaults during construction or through build hooks.
        # Scheduled runs must inherit those fields from the referenced template.
        cron_spec["workflowSpec"] = {"workflowTemplateRef": cron_spec["workflowSpec"]["workflowTemplateRef"]}

        workflow_template_yaml = workflow_template.to_yaml().rstrip()
        cron_workflow_yaml = _yaml.dump(cron_manifest, sort_keys=False).lstrip()
        return f"{workflow_template_yaml}\n---\n{cron_workflow_yaml}"
