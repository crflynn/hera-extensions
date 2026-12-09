"""Create a local Workflow instance from an Argo template or cron definition."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from hera_extensions.local_runner.spec import load_spec

_TEMPLATE_KINDS = {"WorkflowTemplate", "ClusterWorkflowTemplate"}
_CRON_KINDS = {"CronWorkflow", "CronWorkflowTemplate"}


def instantiate(
    definition: Any,
    *,
    name: str | None = None,
    workflow_template: Any | None = None,
) -> dict[str, Any]:
    """Return a Workflow manifest for one local run of a template or cron definition.

    `workflow_template` supplies a local WorkflowTemplate or ClusterWorkflowTemplate
    when a CronWorkflow uses `workflowTemplateRef`. No cluster lookup or schedule
    execution is performed.
    """
    manifest = load_spec(definition)
    kind = manifest.get("kind", "Workflow")
    metadata = manifest.get("metadata", {})
    if not isinstance(metadata, Mapping):
        raise ValueError("definition metadata must be an object")

    if kind in _TEMPLATE_KINDS:
        spec = manifest.get("spec")
    elif kind in _CRON_KINDS:
        cron_spec = manifest.get("spec")
        if not isinstance(cron_spec, Mapping):
            raise ValueError("cron definition spec must be an object")
        workflow_spec = cron_spec.get("workflowSpec")
        if not isinstance(workflow_spec, Mapping):
            raise ValueError("cron definition must contain workflowSpec")
        reference = workflow_spec.get("workflowTemplateRef")
        if reference is None:
            spec = workflow_spec
        else:
            spec = _resolve_template_reference(reference, workflow_spec, workflow_template)
    else:
        raise ValueError(
            f"expected a WorkflowTemplate, ClusterWorkflowTemplate, CronWorkflow, or CronWorkflowTemplate; got {kind!r}"
        )

    if not isinstance(spec, Mapping):
        raise ValueError("workflow spec must be an object")

    result_metadata = dict(metadata)
    result_metadata.pop("generateName", None)
    result_metadata["name"] = name or result_metadata.get("name") or "local-workflow"
    return {
        "apiVersion": manifest.get("apiVersion", "argoproj.io/v1alpha1"),
        "kind": "Workflow",
        "metadata": result_metadata,
        "spec": dict(spec),
    }


def _resolve_template_reference(
    reference: Any,
    cron_spec: Mapping[str, Any],
    workflow_template: Any | None,
) -> dict[str, Any]:
    if not isinstance(reference, Mapping) or not isinstance(reference.get("name"), str):
        raise ValueError("workflowTemplateRef must contain a template name")
    if workflow_template is None:
        raise ValueError("workflowTemplateRef needs a locally supplied workflow_template")

    template = load_spec(workflow_template)
    cluster_scope = reference.get("clusterScope", False)
    expected_kind = "ClusterWorkflowTemplate" if cluster_scope else "WorkflowTemplate"
    if template.get("kind") != expected_kind:
        raise ValueError(f"workflowTemplateRef requires a local {expected_kind}")
    template_metadata = template.get("metadata", {})
    if not isinstance(template_metadata, Mapping) or template_metadata.get("name") != reference["name"]:
        raise ValueError(f"workflowTemplateRef name {reference['name']!r} does not match local template")
    template_spec = template.get("spec")
    if not isinstance(template_spec, Mapping):
        raise ValueError("local workflow template spec must be an object")

    merged = dict(template_spec)
    for field, value in cron_spec.items():
        if field == "workflowTemplateRef":
            continue
        if field == "arguments" and isinstance(value, Mapping):
            merged[field] = _merge_arguments(merged.get(field), value)
        else:
            merged[field] = value
    return merged


def _merge_arguments(template_arguments: Any, cron_arguments: Mapping[str, Any]) -> dict[str, Any]:
    """Apply CronWorkflow parameter overrides by parameter name."""
    if not isinstance(template_arguments, Mapping):
        return dict(cron_arguments)
    merged = dict(template_arguments)
    for field, value in cron_arguments.items():
        if field != "parameters" or not isinstance(value, list):
            merged[field] = value
            continue
        parameters = merged.get(field, [])
        if not isinstance(parameters, list):
            parameters = []
        by_name = {item.get("name"): index for index, item in enumerate(parameters) if isinstance(item, Mapping)}
        result = list(parameters)
        for parameter in value:
            name = parameter.get("name") if isinstance(parameter, Mapping) else None
            if isinstance(name, str) and name in by_name:
                result[by_name[name]] = parameter
            else:
                if isinstance(name, str):
                    by_name[name] = len(result)
                result.append(parameter)
        merged[field] = result
    return merged
