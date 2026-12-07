"""Argo validation passes for template-specific feature families."""

from __future__ import annotations

from collections.abc import Mapping
from collections.abc import Sequence
from typing import Any

from hera_local_runner.validation.helpers import METRIC_NAME
from hera_local_runner.validation.helpers import NAME
from hera_local_runner.validation.helpers import PARAM_NAME
from hera_local_runner.validation.helpers import TEMPLATE_KINDS
from hera_local_runner.validation.helpers import VARIABLE
from hera_local_runner.validation.helpers import find_cycle
from hera_local_runner.validation.helpers import parse_depends
from hera_local_runner.validation.helpers import sequence
from hera_local_runner.validation.helpers import strings
from hera_local_runner.validation.settings import ValidationSettings

ARTIFACT_LOCATIONS = {
    "artifactLocation",
    "s3",
    "gcs",
    "artifactory",
    "hdfs",
    "http",
    "raw",
    "azure",
    "oss",
    "oracle",
    "git",
}


class FeatureChecks:
    """Mixin for checks that operate on normalized Workflow state."""

    manifest: Mapping[str, Any]
    settings: ValidationSettings
    spec: Mapping[str, Any]
    templates: dict[str, Mapping[str, Any]]

    def issue(self, check: str, location: str, message: str) -> None: ...

    def _check_templates(self) -> None:
        defaults = self.spec.get("templateDefaults", {})
        for name, template in self.templates.items():
            loc = f"spec.templates[{name}]"
            kinds = [kind for kind in TEMPLATE_KINDS if template.get(kind) is not None]
            if len(kinds) != 1:
                self.issue("templates", loc, "exactly one template type must be specified")
                continue
            kind = kinds[0]
            if kind in ("container", "script"):
                body = template.get(kind)
                if not isinstance(body, Mapping):
                    continue
                fallback = defaults.get(kind, {}) if isinstance(defaults, Mapping) else {}
                image = body.get("image") or (fallback.get("image") if isinstance(fallback, Mapping) else None)
                if not image:
                    self.issue(
                        "templates", f"{loc}.{kind}.image", "image is required directly or through templateDefaults"
                    )
                if kind == "script" and not body.get("source"):
                    self.issue("templates", f"{loc}.script.source", "script source is required")
            elif kind == "containerSet":
                body = template.get(kind)
                containers = sequence(body.get("containers")) if isinstance(body, Mapping) else []
                if not containers:
                    self.issue(
                        "templates", f"{loc}.containerSet.containers", "ContainerSet must define at least one container"
                    )
            elif kind == "dag":
                body = template.get(kind)
                if isinstance(body, Mapping) and not sequence(body.get("tasks")):
                    self.issue("templates", f"{loc}.dag.tasks", "DAG must define at least one task")
            elif kind == "steps" and not sequence(template.get("steps")):
                self.issue("templates", f"{loc}.steps", "Steps template must define at least one step group")

            retry = template.get("retryStrategy")
            if isinstance(retry, Mapping) and retry.get("retryPolicy") not in (
                None,
                "",
                "Always",
                "OnError",
                "OnFailure",
                "OnTransientError",
            ):
                self.issue("templates", f"{loc}.retryStrategy.retryPolicy", "unknown retry policy")

    def _check_control_flow(self) -> None:
        for name, template in self.templates.items():
            dag = template.get("dag")
            if isinstance(dag, Mapping):
                tasks = [task for task in sequence(dag.get("tasks")) if isinstance(task, Mapping)]
                task_names_list = [task.get("name") for task in tasks]
                task_names = {task_name for task_name in task_names_list if isinstance(task_name, str)}
                seen_names: set[str] = set()
                graph: dict[str, set[str]] = {}
                uses_depends = any(task.get("depends") for task in tasks)
                for task in tasks:
                    task_name = task.get("name")
                    if not isinstance(task_name, str):
                        continue
                    loc = f"spec.templates[{name}].dag.tasks[{task_name}]"
                    if task_name in seen_names:
                        self.issue("control_flow", f"{loc}.name", "task name is not unique")
                    seen_names.add(task_name)
                    dependencies = task.get("dependencies", [])
                    if (
                        not isinstance(dependencies, Sequence)
                        or isinstance(dependencies, (str, bytes))
                        or any(not isinstance(dependency, str) for dependency in dependencies)
                    ):
                        self.issue("control_flow", f"{loc}.dependencies", "dependencies must be a list of task names")
                        dependencies = []
                    dep_names = set(dependencies)
                    if uses_depends and dependencies:
                        self.issue("control_flow", loc, "depends and dependencies cannot be combined in one DAG")
                    if uses_depends and task.get("continueOn"):
                        self.issue("control_flow", loc, "continueOn cannot be used with depends")
                    if (uses_depends or dependencies) and task_name[0].isdigit():
                        self.issue(
                            "control_flow",
                            f"{loc}.name",
                            "task name cannot start with a digit when dependencies are used",
                        )
                    expression = task.get("depends")
                    if expression:
                        if not isinstance(expression, str):
                            self.issue("control_flow", f"{loc}.depends", "depends must be a string")
                        else:
                            parsed = parse_depends(expression)
                            if parsed is None:
                                self.issue("control_flow", f"{loc}.depends", "depends expression has invalid syntax")
                            else:
                                dep_names.update(parsed)
                    for dependency in dep_names:
                        if dependency not in task_names:
                            self.issue(
                                "control_flow",
                                f"{loc}.dependencies",
                                f"dependency {dependency!r} is not defined",
                            )
                    graph[task_name] = dep_names & task_names
                cycle = find_cycle(graph)
                if cycle:
                    self.issue(
                        "control_flow",
                        f"spec.templates[{name}].dag.tasks",
                        f"dependency cycle: {' -> '.join(cycle)}",
                    )

            step_names: set[str] = set()
            for group_index, group in enumerate(sequence(template.get("steps"))):
                if not isinstance(group, Sequence) or isinstance(group, (str, bytes)) or not group:
                    self.issue(
                        "control_flow",
                        f"spec.templates[{name}].steps[{group_index}]",
                        "step group must be a non-empty list",
                    )
                    continue
                for step_index, step in enumerate(group):
                    if isinstance(step, Mapping) and isinstance(step.get("name"), str):
                        step_name = step["name"]
                        if step_name in step_names:
                            self.issue(
                                "control_flow",
                                f"spec.templates[{name}].steps[{group_index}].steps[{step_index}].name",
                                "step name is not unique",
                            )
                        step_names.add(step_name)

    def _check_artifacts(self) -> None:
        for name, template in self.templates.items():
            loc = f"spec.templates[{name}]"
            for section in ("inputs", "outputs"):
                content = template.get(section, {})
                if not isinstance(content, Mapping):
                    continue
                for kind in ("parameters", "artifacts"):
                    names: set[str] = set()
                    for index, item in enumerate(sequence(content.get(kind))):
                        if not isinstance(item, Mapping):
                            continue
                        item_loc = f"{loc}.{section}.{kind}[{index}]"
                        item_name = item.get("name")
                        if isinstance(item_name, str) and item_name in names:
                            self.issue("artifacts", f"{item_loc}.name", f"duplicate {kind[:-1]} name {item_name!r}")
                        if isinstance(item_name, str):
                            names.add(item_name)
                        if kind == "artifacts":
                            if section == "inputs" and item.get("from"):
                                self.issue("artifacts", f"{item_loc}.from", "from is not valid on an artifact input")
                            if (
                                section == "outputs"
                                and item.get("path")
                                and (template.get("dag") is not None or template.get("steps") is not None)
                            ):
                                self.issue(
                                    "artifacts",
                                    f"{item_loc}.path",
                                    "artifact output path is valid only for leaf templates",
                                )
                        elif section == "outputs":
                            value = item.get("value")
                            value_from = item.get("valueFrom")
                            if value is not None and value_from is not None:
                                self.issue(
                                    "artifacts", item_loc, "output parameter cannot set both value and valueFrom"
                                )
                            if value is None and value_from is None:
                                self.issue("artifacts", item_loc, "output parameter requires value or valueFrom")

    def _check_variables(self) -> None:
        for path, value in strings(self.manifest):
            if "{{" in value and "}}" not in value:
                self.issue("variables", path, "unclosed Argo variable delimiter")
            if "}}" in value and "{{" not in value:
                self.issue("variables", path, "unmatched Argo variable delimiter")
            for match in VARIABLE.finditer(value):
                expression = match.group(1).strip()
                if expression.startswith("="):
                    if not expression[1:].strip():
                        self.issue("variables", path, "expression tag cannot be empty")
                    continue
                root = expression.split(".", 1)[0]
                if root not in {
                    "workflow",
                    "inputs",
                    "outputs",
                    "tasks",
                    "steps",
                    "item",
                    "pod",
                    "retries",
                    "lastRetry",
                    "cronworkflow",
                }:
                    self.issue("variables", path, f"unrecognized Argo variable root {root!r}")

    def _check_metrics(self) -> None:
        for name, template in self.templates.items():
            metrics = template.get("metrics")
            if not isinstance(metrics, Mapping):
                continue
            for index, metric in enumerate(sequence(metrics.get("prometheus"))):
                if not isinstance(metric, Mapping):
                    continue
                loc = f"spec.templates[{name}].metrics.prometheus[{index}]"
                metric_name = metric.get("name", "")
                if not isinstance(metric_name, str) or not METRIC_NAME.fullmatch(metric_name):
                    self.issue("metrics", f"{loc}.name", "invalid Prometheus metric name")
                if not metric.get("help"):
                    self.issue("metrics", f"{loc}.help", "metric help text is required")

    def _check_name(self, name: Any, location: str, check: str) -> None:
        if not isinstance(name, str) or not name:
            self.issue(check, location, "name is required")
        elif len(name) > 128 or not NAME.fullmatch(name):
            self.issue(
                check, location, "name must be at most 128 characters and use alphanumeric characters or hyphens"
            )

    def _check_param_name(self, name: Any, location: str) -> None:
        if not isinstance(name, str) or not name:
            self.issue("metadata", location, "name is required")
        elif not PARAM_NAME.fullmatch(name):
            self.issue("metadata", location, "parameter or artifact name must use alphanumeric characters, '_' or '-'")
