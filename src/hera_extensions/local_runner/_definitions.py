"""Normalize local run inputs before planning an ordinary Workflow."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from hera_extensions.helm.cron_workflow_template import CronWorkflowTemplate
from hera_extensions.local_runner.spec import load_spec
from hera_extensions.validation import Issue

_CRON_SPEC = "spec.workflowSpec"
_REF = f"{_CRON_SPEC}.workflowTemplateRef"


class DefinitionError(ValueError):
    def __init__(self, location: str, message: str) -> None:
        self.issue = Issue(location=location, message=message)
        super().__init__(str(self.issue))


def workflow_manifest(workflow: Any, workflow_template: Any) -> dict[str, Any]:
    if isinstance(workflow, CronWorkflowTemplate):
        if not workflow.name:
            raise DefinitionError("metadata.name", "CronWorkflowTemplate requires a name")
        workflow = workflow._build_workflow_template()

    manifest = load_spec(workflow)
    kind = manifest.get("kind")
    if kind == "CronWorkflow":
        cron_spec = _object(manifest.get("spec"), "spec")
        spec = _object(cron_spec.get("workflowSpec"), _CRON_SPEC)
        if "workflowTemplateRef" in spec:
            spec = _resolve_reference(manifest, spec, workflow_template)
        else:
            _reject_unused_template(workflow_template)
    else:
        _reject_unused_template(workflow_template)
        if kind not in ("WorkflowTemplate", "ClusterWorkflowTemplate"):
            return manifest
        spec = _object(manifest.get("spec"), "spec")

    # Status belongs to the definition, not to the run being created.
    manifest.pop("status", None)
    manifest["kind"] = "Workflow"
    manifest["spec"] = spec
    return manifest


def _reject_unused_template(workflow_template: Any) -> None:
    if workflow_template is not None:
        raise DefinitionError("workflow_template", "only valid for a CronWorkflow with workflowTemplateRef")


def _resolve_reference(cron: Mapping[str, Any], spec: Mapping[str, Any], workflow_template: Any) -> Mapping[str, Any]:
    reference = _object(spec["workflowTemplateRef"], _REF)
    for field in reference:
        if field not in ("name", "clusterScope"):
            raise DefinitionError(f"{_REF}.{field}", "field is not supported by the local runner")
    name = reference.get("name")
    if not isinstance(name, str) or not name:
        raise DefinitionError(f"{_REF}.name", "expected a non-empty template name")
    cluster_scope = reference.get("clusterScope", False)
    if not isinstance(cluster_scope, bool):
        raise DefinitionError(f"{_REF}.clusterScope", "expected a boolean")
    kind = "ClusterWorkflowTemplate" if cluster_scope else "WorkflowTemplate"
    if workflow_template is None:
        raise DefinitionError(_REF, f"pass the local {kind} {name!r} as workflow_template")

    template = load_spec(workflow_template)
    if template.get("kind") != kind:
        raise DefinitionError(_REF, f"expected a local {kind}")
    if template.get("apiVersion", "argoproj.io/v1alpha1") != "argoproj.io/v1alpha1":
        raise DefinitionError("workflow_template.apiVersion", "expected argoproj.io/v1alpha1")
    metadata = _object(template.get("metadata"), "workflow_template.metadata")
    if metadata.get("name") != name:
        raise DefinitionError(f"{_REF}.name", f"reference name {name!r} does not match the local template")
    if not cluster_scope:
        cron_metadata = _object(cron.get("metadata", {}), "metadata")
        namespace = cron_metadata.get("namespace")
        template_namespace = metadata.get("namespace")
        if namespace and template_namespace and namespace != template_namespace:
            raise DefinitionError(_REF, f"template namespace {template_namespace!r} does not match {namespace!r}")

    base = _object(template.get("spec"), "workflow_template.spec")
    if "templates" in spec:
        raise DefinitionError(f"{_CRON_SPEC}.templates", "cannot combine inline templates with workflowTemplateRef")
    merged = dict(base)
    merged.update((field, value) for field, value in spec.items() if field != "workflowTemplateRef")
    if "arguments" in spec:
        merged["arguments"] = _merge_arguments(base.get("arguments", {}), spec["arguments"])
    return merged


def _merge_arguments(template_arguments: Any, cron_arguments: Any) -> dict[str, Any]:
    template_path = "workflow_template.spec.arguments"
    cron_path = f"{_CRON_SPEC}.arguments"
    base = _object(template_arguments, template_path)
    overrides = _object(cron_arguments, cron_path)
    parameters = _parameters(base, template_path)
    for name, parameter in _parameters(overrides, cron_path).items():
        inherited = parameters.get(name)
        if inherited is None:
            parameters[name] = parameter
            continue
        merged = {**inherited, **parameter}
        # An omitted/null value does not replace a literal value from the template.
        if parameter.get("value") is None and inherited.get("value") is not None:
            merged["value"] = inherited["value"]
        parameters[name] = merged
    return {**base, **overrides, "parameters": list(parameters.values())}


def _parameters(arguments: Mapping[str, Any], path: str) -> dict[str, Mapping[str, Any]]:
    items = arguments.get("parameters", [])
    if not isinstance(items, list):
        raise DefinitionError(f"{path}.parameters", "expected a list")
    parameters: dict[str, Mapping[str, Any]] = {}
    for index, item in enumerate(items):
        location = f"{path}.parameters[{index}]"
        parameter = _object(item, location)
        name = parameter.get("name")
        if not isinstance(name, str) or not name:
            raise DefinitionError(f"{location}.name", "expected a non-empty parameter name")
        if name in parameters:
            raise DefinitionError(f"{location}.name", f"duplicate parameter name {name!r}")
        parameters[name] = parameter
    return parameters


def _object(value: Any, location: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise DefinitionError(location, "expected an object")
    return value
