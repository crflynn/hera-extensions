"""Argo manifest and Workflow-level validation passes."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from hera_extensions.validation.features import ARTIFACT_LOCATIONS
from hera_extensions.validation.features import FeatureChecks
from hera_extensions.validation.helpers import named_values
from hera_extensions.validation.helpers import sequence
from hera_extensions.validation.issues import Issue
from hera_extensions.validation.settings import ValidationSettings


class WorkflowValidator(FeatureChecks):
    """Run configured static Argo checks against one Workflow manifest."""

    def __init__(self, manifest: Mapping[str, Any], settings: ValidationSettings) -> None:
        self.manifest = manifest
        self.settings = settings
        self.issues: list[Issue] = []
        self.spec: Mapping[str, Any] = {}
        self.templates: dict[str, Mapping[str, Any]] = {}

    def issue(self, check: str, location: str, message: str) -> None:
        self.issues.append(Issue(source="argo", check=check, location=location, message=message))

    def check(self) -> None:
        if self.settings.manifest:
            self._check_manifest()
        if not isinstance(self.manifest, Mapping):
            return

        raw_spec = self.manifest.get("spec")
        if not isinstance(raw_spec, Mapping):
            return
        self.spec = raw_spec

        raw_templates = sequence(self.spec.get("templates"))
        for index, item in enumerate(raw_templates):
            if isinstance(item, Mapping) and isinstance(item.get("name"), str):
                name = item["name"]
                if name in self.templates:
                    if self.settings.metadata:
                        self.issue("metadata", f"spec.templates[{name}].name", "template name is not unique")
                else:
                    self.templates[name] = item
            elif self.settings.manifest:
                self.issue("manifest", f"spec.templates[{index}]", "expected a template object with a name")

        if self.settings.metadata:
            self._check_metadata()
        if self.settings.workflow:
            self._check_workflow()
        if self.settings.references:
            self._check_references()
        if self.settings.arguments:
            self._check_arguments()
        if self.settings.templates:
            self._check_templates()
        if self.settings.control_flow:
            self._check_control_flow()
        if self.settings.artifacts:
            self._check_artifacts()
        if self.settings.variables:
            self._check_variables()
        if self.settings.metrics:
            self._check_metrics()

    def _check_manifest(self) -> None:
        if not isinstance(self.manifest, Mapping):
            self.issue("manifest", "workflow", "expected a manifest object")
            return
        if self.manifest.get("apiVersion") not in (None, "argoproj.io/v1alpha1"):
            self.issue("manifest", "apiVersion", "expected argoproj.io/v1alpha1")
        if self.manifest.get("kind", "Workflow") != "Workflow":
            self.issue("manifest", "kind", "expected kind Workflow")
        if not isinstance(self.manifest.get("metadata", {}), Mapping):
            self.issue("manifest", "metadata", "expected an object")
        spec = self.manifest.get("spec")
        if not isinstance(spec, Mapping):
            self.issue("manifest", "spec", "expected an object")
            return
        templates = spec.get("templates")
        if templates is None and spec.get("workflowTemplateRef"):
            return
        if not isinstance(templates, list):
            self.issue("manifest", "spec.templates", "expected a list of templates")

    def _check_metadata(self) -> None:
        metadata = self.manifest.get("metadata", {})
        if isinstance(metadata, Mapping):
            name = metadata.get("name", "")
            generate_name = metadata.get("generateName", "")
            if name and (not isinstance(name, str) or len(name) > 63):
                self.issue("metadata", "metadata.name", "Workflow name must be at most 63 characters")
            if generate_name and not isinstance(generate_name, str):
                self.issue("metadata", "metadata.generateName", "expected a string")
        for name, template in self.templates.items():
            loc = f"spec.templates[{name}]"
            self._check_name(name, f"{loc}.name", "metadata")
            for section in ("inputs", "outputs"):
                content = template.get(section, {})
                if not isinstance(content, Mapping):
                    continue
                for kind in ("parameters", "artifacts"):
                    for index, value in enumerate(sequence(content.get(kind))):
                        if isinstance(value, Mapping):
                            self._check_param_name(value.get("name"), f"{loc}.{section}.{kind}[{index}].name")
            dag = template.get("dag")
            if isinstance(dag, Mapping):
                for index, task in enumerate(sequence(dag.get("tasks"))):
                    if isinstance(task, Mapping):
                        self._check_name(task.get("name"), f"{loc}.dag.tasks[{index}].name", "metadata")
            for group_index, group in enumerate(sequence(template.get("steps"))):
                for step_index, task in enumerate(sequence(group)):
                    if isinstance(task, Mapping):
                        self._check_name(
                            task.get("name"),
                            f"{loc}.steps[{group_index}].steps[{step_index}].name",
                            "metadata",
                        )

    def _check_workflow(self) -> None:
        entrypoint = self.spec.get("entrypoint")
        template_ref = self.spec.get("workflowTemplateRef")
        if (not isinstance(entrypoint, str) or not entrypoint) and not template_ref:
            self.issue("workflow", "spec.entrypoint", "workflow entrypoint is required")
        if not self.templates and not template_ref:
            self.issue("workflow", "spec.templates", "workflow must define at least one template")
        if template_ref and self.spec.get("templates"):
            self.issue("workflow", "spec.templates", "templates cannot be set with workflowTemplateRef")

    def _check_references(self) -> None:
        entrypoint = self.spec.get("entrypoint")
        if isinstance(entrypoint, str) and entrypoint and entrypoint not in self.templates:
            # A workflowTemplateRef can provide the entrypoint, but this API has
            # no referenced objects to resolve offline.
            if not self.spec.get("workflowTemplateRef"):
                self.issue("references", "spec.entrypoint", f"template {entrypoint!r} is not defined")
        for name, template in self.templates.items():
            dag = template.get("dag")
            if isinstance(dag, Mapping):
                for index, task in enumerate(sequence(dag.get("tasks"))):
                    self._check_task_template_ref(name, "dag", index, 0, task)
            for group_index, group in enumerate(sequence(template.get("steps"))):
                for step_index, task in enumerate(sequence(group)):
                    self._check_task_template_ref(name, "steps", group_index, step_index, task)

    def _check_task_template_ref(self, name: str, section: str, index: int, item_index: int, task: Any) -> None:
        if not isinstance(task, Mapping):
            return
        loc = f"spec.templates[{name}].{section}[{index}]"
        if section == "steps":
            loc += f".steps[{item_index}]"
        template_name = task.get("template")
        template_ref = task.get("templateRef")
        if template_name and template_ref:
            self.issue("references", loc, "template and templateRef cannot both be set")
        elif isinstance(template_name, str) and template_name not in self.templates:
            self.issue("references", f"{loc}.template", f"template {template_name!r} is not defined")
        elif isinstance(template_ref, Mapping) and (not template_ref.get("name") or not template_ref.get("template")):
            self.issue("references", f"{loc}.templateRef", "templateRef requires name and template")
        elif not template_name and not template_ref:
            self.issue("references", loc, "template or templateRef is required")

    def _check_arguments(self) -> None:
        workflow_args = self.spec.get("arguments", {})
        if isinstance(workflow_args, Mapping):
            self._check_argument_list(workflow_args, "spec.arguments", self.settings.lint_mode)
        for name, template in self.templates.items():
            for task, location in self._template_calls(name, template):
                args = task.get("arguments", {})
                if not isinstance(args, Mapping):
                    continue
                self._check_argument_list(args, f"{location}.arguments", False)
                template_name = task.get("template")
                callee = self.templates.get(template_name) if isinstance(template_name, str) else None
                if callee is None:
                    # External template declarations are not available to the offline validator.
                    continue
                provided = named_values(args.get("parameters"))
                callee_inputs = callee.get("inputs", {})
                declared = named_values(callee_inputs.get("parameters")) if isinstance(callee_inputs, Mapping) else {}
                for param_name, param in declared.items():
                    if param_name not in provided and param.get("default") is None:
                        self.issue(
                            "arguments",
                            f"{location}.arguments.parameters",
                            f"required input parameter {param_name!r} is not provided",
                        )
                for param_name in provided.keys() - declared.keys():
                    self.issue(
                        "arguments",
                        f"{location}.arguments.parameters[{param_name}]",
                        f"template input parameter {param_name!r} is not declared",
                    )

    def _template_calls(self, name: str, template: Mapping[str, Any]):
        dag = template.get("dag")
        if isinstance(dag, Mapping):
            for index, task in enumerate(sequence(dag.get("tasks"))):
                if isinstance(task, Mapping):
                    yield task, f"spec.templates[{name}].dag.tasks[{task.get('name', index)}]"
        for group_index, group in enumerate(sequence(template.get("steps"))):
            for step_index, task in enumerate(sequence(group)):
                if isinstance(task, Mapping):
                    yield task, f"spec.templates[{name}].steps[{group_index}].steps[{task.get('name', step_index)}]"

    def _check_argument_list(self, value: Mapping[str, Any], location: str, allow_empty: bool) -> None:
        for kind in ("parameters", "artifacts"):
            names: set[str] = set()
            for index, item in enumerate(sequence(value.get(kind))):
                loc = f"{location}.{kind}[{index}]"
                if not isinstance(item, Mapping):
                    self.issue("arguments", loc, "expected an object")
                    continue
                name = item.get("name")
                self._check_param_name(name, f"{loc}.name")
                if isinstance(name, str) and name in names:
                    self.issue("arguments", f"{loc}.name", f"duplicate {kind[:-1]} name {name!r}")
                if isinstance(name, str):
                    names.add(name)
                if kind == "parameters":
                    if not allow_empty and item.get("value") is None and item.get("valueFrom") is None:
                        self.issue("arguments", loc, "value or valueFrom is required")
                    enum = item.get("enum")
                    if enum is not None and (not isinstance(enum, list) or not enum):
                        self.issue("arguments", f"{loc}.enum", "enum must contain at least one value")
                    elif isinstance(enum, list) and item.get("value") is not None and item["value"] not in enum:
                        self.issue("arguments", f"{loc}.value", "value must be present in enum")
                elif (
                    not item.get("from")
                    and not item.get("fromExpression")
                    and not any(item.get(key) is not None for key in ARTIFACT_LOCATIONS)
                ):
                    self.issue("arguments", loc, "artifact from or location is required")
