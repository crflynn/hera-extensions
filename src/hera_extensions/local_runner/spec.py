"""Load an Argo workflow spec, check it against the supported subset, and build an execution plan.

The checks use allowlists of Argo field names.
A field that is not listed is reported as unsupported rather than ignored, so local runs never skip behavior silently.
Only the entrypoint and the templates it references, directly or through DAG and Steps templates, are checked;
unused templates are ignored.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections.abc import Mapping
from typing import Any
from typing import Literal
from typing import cast

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from hera_extensions.local_runner import _fanout
from hera_extensions.local_runner import constructors
from hera_extensions.local_runner import templating
from hera_extensions.validation import Issue

_WORKFLOW_KEYS = {"apiVersion", "kind", "metadata", "spec"}
_METADATA_KEYS = {"name", "generateName", "namespace", "labels", "annotations"}
_SPEC_KEYS = {"entrypoint", "arguments", "templates", "onExit", "activeDeadlineSeconds"}
_TEMPLATE_TYPES = {
    "container",
    "containerSet",
    "dag",
    "data",
    "http",
    "plugin",
    "resource",
    "script",
    "steps",
    "suspend",
}
_SUPPORTED_TYPES = {"dag", "script", "steps"}
_TEMPLATE_KEYS = {"name", "inputs", "activeDeadlineSeconds", "timeout", "pendingTimeout"}
_CONTINUE_ON_KEYS = {"failed", "error"}
_SCRIPT_KEYS = {"image", "command", "source", "args", "env"}
_CONTAINER_KEYS = {"image", "command", "args"}
_REGISTRY_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
_IMAGE_COMPONENT = r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
_IMAGE_REFERENCE = re.compile(
    rf"(?:(?:{_REGISTRY_LABEL}(?:\.{_REGISTRY_LABEL})*|\[[0-9A-Fa-f:]+\])(?::[0-9]+)?/)?"
    rf"(?P<path>{_IMAGE_COMPONENT}(?:/{_IMAGE_COMPONENT})*)"
    r"(?::[A-Za-z0-9_][A-Za-z0-9_.-]{0,127})?"
    r"(?:@(?:sha256:[0-9a-f]{64}|sha384:[0-9a-f]{96}|sha512:[0-9a-f]{128}))?"
)
_BARE_IMAGE_ID = re.compile(r"[0-9a-f]{64}")
_INVALID_ARGV_CHARACTER = re.compile(r"[\0\ud800-\udfff]")
_RETRY_STRATEGY_KEYS = {"limit", "backoff", "retryPolicy"}
_RETRY_POLICY_VALUES = {"Always", "OnError", "OnFailure"}
_RETRY_BACKOFF_KEYS = {"duration", "factor", "cap", "maxDuration"}
_MAX_RETRY_LIMIT = 10
_MAX_RETRY_FACTOR = 2**31 - 1
_MAX_RETRY_DURATION_SECONDS = (2**63 - 1) / 1_000_000_000
_RETRY_DURATION_PART = re.compile(r"([0-9]+(?:\.[0-9]+)?)(ns|us|µs|μs|ms|s|m|h)")
_RETRY_DURATION_UNIT_SECONDS = {
    "ns": 1e-9,
    "us": 1e-6,
    "µs": 1e-6,
    "μs": 1e-6,
    "ms": 1e-3,
    "s": 1,
    "m": 60,
    "h": 3600,
}
_PYTHON_COMMANDS = (["python"], ["python3"])
_INPUTS_KEYS = {"parameters"}
_INPUT_PARAMETER_KEYS = {"name", "value", "default", "description"}
_DAG_KEYS = {"tasks", "failFast"}
_TASK_KEYS = {
    "name",
    "template",
    "arguments",
    "continueOn",
    "depends",
    "dependencies",
    "when",
    "withItems",
    "withParam",
    "withSequence",
}
_STEP_KEYS = {"name", "template", "arguments", "when", "withItems", "withParam", "withSequence", "continueOn"}
_ARGUMENTS_KEYS = {"parameters"}
_OUTPUT_PARAMETER_KEYS = {"name", "valueFrom", "description"}
_ARTIFACT_DECLARATION_KEYS = {"name", "path"}
_ARTIFACT_ARGUMENT_KEYS = {"name", "from"}
_FANOUT_FIELDS = ("withItems", "withParam", "withSequence")
_ARTIFACT_REFERENCE = re.compile(
    r"\{\{(tasks|steps)\.([A-Za-z0-9][A-Za-z0-9_-]*)\.outputs\.artifacts\.([A-Za-z0-9][A-Za-z0-9_-]*)\}\}"
)
_WINDOWS_DEVICE_NAME = re.compile(r"con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]", re.IGNORECASE)
_ARGUMENT_PARAMETER_KEYS = {"name", "value", "description"}
_TASK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
_WHEN = re.compile(
    r"""\s*\{\{\s*((?:item(?:\.[A-Za-z_][A-Za-z0-9_.-]*)?|tasks\.[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:outputs\.result|status)|steps\.[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:outputs\.result|status)|workflow\.status|workflow\.parameters\.[A-Za-z0-9_][A-Za-z0-9_.-]*|inputs\.parameters\.[A-Za-z0-9_][A-Za-z0-9_.-]*))\s*\}\}\s*(==|!=)\s*(?:'([^']*)'|"([^"]*)"|([A-Za-z0-9_.:/-]+))\s*\Z"""
)
_DEPENDS_TOKEN = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9_-]*(?:\.(?:AnySucceeded|AllFailed|Succeeded|Failed|Skipped|Omitted|Errored))?|&&|\|\||[()!]"
)
_DependsPhase = Literal["Succeeded", "Failed", "Skipped", "Omitted", "Errored", "AnySucceeded", "AllFailed"]
_RetryPolicy = Literal["Always", "OnError", "OnFailure"]
_ExecutableKind = Literal["script", "container"]
_TemplateKind = Literal["dag", "steps", "script", "container"]
_EXECUTABLE_KINDS = {"script", "container"}
_UNSIGNED_INTEGER = re.compile(r"[0-9]+\Z")


def _retry_limit(value: Any) -> int | None:
    if type(value) is int:
        return value if 0 <= value <= _MAX_RETRY_LIMIT else None
    if not isinstance(value, str) or not value.isdecimal():
        return None
    try:
        parsed = int(value)
    except ValueError:
        return None
    return parsed if parsed <= _MAX_RETRY_LIMIT else None


def _retry_factor(value: Any) -> int | None:
    if type(value) is int:
        parsed = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        try:
            parsed = int(value)
        except ValueError:
            return None
    else:
        return None
    return parsed if 0 <= parsed <= _MAX_RETRY_FACTOR else None


def _retry_policy(value: Any) -> _RetryPolicy | None:
    return value if isinstance(value, str) and value in _RETRY_POLICY_VALUES else None


def _retry_duration_seconds(value: Any) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    if _UNSIGNED_INTEGER.fullmatch(value):
        try:
            seconds = float(int(value))
        except (OverflowError, ValueError):
            return None
        return seconds if math.isfinite(seconds) and seconds <= _MAX_RETRY_DURATION_SECONDS else None

    position = 0
    seconds = 0.0
    while position < len(value):
        match = _RETRY_DURATION_PART.match(value, position)
        if match is None:
            return None
        try:
            part = float(match.group(1)) * _RETRY_DURATION_UNIT_SECONDS[match.group(2)]
        except (OverflowError, ValueError):
            return None
        seconds += part
        if not math.isfinite(seconds) or seconds > _MAX_RETRY_DURATION_SECONDS:
            return None
        position = match.end()
    return seconds


def _template_timeout_seconds(value: Any) -> float | None:
    if not isinstance(value, str) or not value or _UNSIGNED_INTEGER.fullmatch(value):
        return None
    seconds = _retry_duration_seconds(value)
    return seconds if seconds is not None and seconds > 0 else None


def _artifact_path_parts(value: str) -> tuple[str, ...] | None:
    """Return portable comparison components for a normalized relative path."""
    if unicodedata.normalize("NFC", value) != value:
        return None
    parts = value.split("/")
    for part in parts:
        if (
            not part
            or part != part.strip()
            or part.endswith(".")
            or any(char in '\\:<>"|?*{}' or unicodedata.category(char).startswith("C") for char in part)
            or _WINDOWS_DEVICE_NAME.fullmatch(part.partition(".")[0].rstrip())
        ):
            return None
    return tuple(unicodedata.normalize("NFC", part.casefold()) for part in parts)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class InputParameter(_Frozen):
    name: str
    default: str | None


class ArtifactSpec(_Frozen):
    name: str
    path: str


class OutputParameter(_Frozen):
    name: str
    path: str


class ArtifactReference(_Frozen):
    task: str
    artifact: str


class RetryBackoff(_Frozen):
    duration_seconds: float
    factor: int
    cap_seconds: float | None
    max_duration_seconds: float | None


class _ExecutableTemplate(_Frozen):
    name: str
    inputs: tuple[InputParameter, ...]
    input_artifacts: tuple[ArtifactSpec, ...] = ()
    output_artifacts: tuple[ArtifactSpec, ...] = ()
    output_parameters: tuple[OutputParameter, ...] = ()
    active_deadline_seconds: int | None = None
    timeout_seconds: float | None = None
    pending_timeout_seconds: float | None = None
    retry_backoff: RetryBackoff | None = None
    retry_limit: int = 0
    retry_policy: _RetryPolicy = "OnFailure"


class ScriptTemplate(_ExecutableTemplate):
    image: str | None
    source: str
    entrypoint: str | None = None
    """`<module>:<function>` for a Hera runner-constructor script; `None` for an inline script."""


class ContainerTemplate(_ExecutableTemplate):
    image: str
    command: tuple[str, ...]
    args: tuple[str, ...]


class WhenCondition(_Frozen):
    """A workflow-context string comparison condition."""

    reference: str
    operator: Literal["==", "!="]
    value: str


class DependsToken(_Frozen):
    """One task-status test or boolean operator in reverse Polish notation."""

    kind: Literal["status", "and", "or", "not"]
    task: str | None = None
    phase: _DependsPhase | None = None


class Node(_Frozen):
    """One schedulable unit: a DAG task, a step, or a standalone executable."""

    name: str
    template: str
    arguments: dict[str, str]
    dependencies: frozenset[str]
    artifact_arguments: dict[str, ArtifactReference] = Field(default_factory=dict)
    continue_on_failed: bool = False
    continue_on_error: bool = False
    depends: tuple[DependsToken, ...] | None = None
    when: WhenCondition | None = None
    item: _fanout.ItemScalar | dict[str, _fanout.ItemScalar] | None = None
    with_param_from: str | None = None
    with_param_input: str | None = None
    with_param_parameter: str | None = None
    with_sequence_spec: dict[str, Any] | None = None
    with_sequence_sources: dict[Literal["count", "start", "end"], str] | None = None
    with_sequence_parameters: dict[Literal["count", "start", "end"], str] | None = None
    with_sequence_format_parameter: str | None = None
    with_sequence_format_source: str | None = None
    with_sequence_format_input: str | None = None
    with_sequence_inputs: dict[Literal["count", "start", "end"], str] | None = None

    @property
    def is_dynamic_fanout(self) -> bool:
        return (
            self.with_param_from is not None
            or self.with_param_input is not None
            or self.with_param_parameter is not None
            or self.with_sequence_sources is not None
            or self.with_sequence_parameters is not None
            or self.with_sequence_inputs is not None
            or self.with_sequence_format_parameter is not None
            or self.with_sequence_format_source is not None
            or self.with_sequence_format_input is not None
        )


class GraphTemplate(_Frozen):
    """A DAG or Steps template, or a one-node graph for a standalone Script or Container.

    Node names are local to the template, as Argo scopes `{{tasks.<name>}}` and `{{steps.<name>}}`.
    """

    name: str
    kind: _TemplateKind
    reference_prefix: Literal["tasks", "steps"]
    fail_fast: bool
    inputs: tuple[InputParameter, ...]
    nodes: dict[str, Node]
    output_parameters: dict[str, tuple[str, str]] = Field(default_factory=dict)
    """Declared output name to (local task or step, its output parameter name)."""


class Plan(_Frozen):
    entrypoint: str
    workflow_parameters: dict[str, str | None]
    root: GraphTemplate
    graphs: dict[str, GraphTemplate]
    """Every DAG and Steps template that the entrypoint calls, directly or through other templates."""
    executables: dict[str, ScriptTemplate | ContainerTemplate]
    active_deadline_seconds: int | None = None
    on_exit: GraphTemplate | None = None

    def is_graph(self, node: Node) -> bool:
        """Whether `node` calls a DAG or Steps template rather than an executable."""
        return node.template in self.graphs


def _executable_graph(executable: ScriptTemplate | ContainerTemplate) -> GraphTemplate:
    name = executable.name
    node = Node(
        name=name,
        template=name,
        arguments={parameter.name: f"{{{{inputs.parameters.{parameter.name}}}}}" for parameter in executable.inputs},
        dependencies=frozenset(),
    )
    return GraphTemplate(
        name=name,
        kind="container" if isinstance(executable, ContainerTemplate) else "script",
        reference_prefix="tasks",
        fail_fast=True,
        inputs=executable.inputs,
        nodes={node.name: node},
    )


def load_spec(workflow: Any) -> dict[str, Any]:
    """Return the Argo manifest for a Hera `Workflow` or an already serialized manifest.

    Building a Hera workflow is local and does not contact an Argo server.
    """
    if isinstance(workflow, Mapping):
        return json.loads(json.dumps(workflow))
    to_dict = getattr(workflow, "to_dict", None)
    if callable(to_dict):
        return to_dict()
    raise TypeError(f"expected a Hera Workflow or a workflow mapping, got {type(workflow).__name__}")


def build_plan(manifest: Mapping[str, Any], *, allow_containers: bool = False) -> tuple[Plan | None, list[Issue]]:
    """Check `manifest` and return an execution plan, or `None` and the issues that block it."""
    checker = _Checker(allow_containers=allow_containers)
    plan = checker.check(manifest)
    return (plan if not checker.issues else None), checker.issues


def _as_string(value: Any) -> str:
    return templating.parameter_value(value)


class _Checker:
    def __init__(self, *, allow_containers: bool) -> None:
        self.issues: list[Issue] = []
        self.templates: dict[str, dict[str, Any]] = {}
        self.globals: set[str] = set()
        self.kinds: dict[str, _TemplateKind | None] = {}
        self.executables: dict[str, ScriptTemplate | ContainerTemplate | None] = {}
        self.graphs: dict[str, GraphTemplate] = {}
        self.allow_containers = allow_containers
        self.allow_workflow_status = False

    def issue(self, location: str, message: str) -> None:
        self.issues.append(Issue(location=location, message=message))

    def keys(self, value: Any, allowed: set[str], location: str) -> dict[str, Any]:
        if not isinstance(value, Mapping):
            self.issue(location, f"expected an object, got {type(value).__name__}")
            return {}
        for key in value:
            if key not in allowed:
                self.issue(f"{location}.{key}", "field is not supported by the local runner")
        return dict(value)

    def expand_fanout_depends(
        self,
        tokens: tuple[DependsToken, ...],
        fanout_names: set[str],
        dynamic_fanout_names: set[str],
        expanded_names: dict[str, list[str]],
        location: str,
    ) -> tuple[DependsToken, ...] | None:
        expanded: list[DependsToken] = []
        for token in tokens:
            if token.kind != "status" or token.task is None:
                expanded.append(token)
                continue
            if token.task in dynamic_fanout_names:
                expanded.append(token)
                continue
            if token.task not in fanout_names:
                if token.phase in ("AnySucceeded", "AllFailed"):
                    self.issue(location, f".{token.phase} is only supported for DAG fan-out tasks")
                    return None
                expanded.append(token)
                continue
            if token.phase == "Succeeded":
                # Argo group phases treat skipped and omitted items as non-failures.
                for index, name in enumerate(expanded_names[token.task]):
                    expanded.append(DependsToken(kind="status", task=name, phase="Failed"))
                    expanded.append(DependsToken(kind="not"))
                    expanded.append(DependsToken(kind="status", task=name, phase="Errored"))
                    expanded.append(DependsToken(kind="not"))
                    expanded.append(DependsToken(kind="and"))
                    if index:
                        expanded.append(DependsToken(kind="and"))
                continue
            if token.phase == "Failed":
                for index, name in enumerate(expanded_names[token.task]):
                    expanded.append(DependsToken(kind="status", task=name, phase="Failed"))
                    if index:
                        expanded.append(DependsToken(kind="or"))
                for index, name in enumerate(expanded_names[token.task]):
                    expanded.append(DependsToken(kind="status", task=name, phase="Errored"))
                    if index:
                        expanded.append(DependsToken(kind="or"))
                expanded.append(DependsToken(kind="not"))
                expanded.append(DependsToken(kind="and"))
                continue
            if token.phase == "AnySucceeded":
                phase, operator = "Succeeded", "or"
            elif token.phase == "AllFailed":
                phase, operator = "Failed", "and"
            elif token.phase == "Errored":
                phase, operator = "Errored", "or"
            elif token.phase in ("Skipped", "Omitted"):
                # Task-group phases ignore skipped and omitted items; neither can match for a fan-out group.
                name = expanded_names[token.task][0]
                expanded.append(DependsToken(kind="status", task=name, phase="Succeeded"))
                expanded.append(DependsToken(kind="status", task=name, phase="Failed"))
                expanded.append(DependsToken(kind="and"))
                continue
            else:
                self.issue(
                    location,
                    "DAG fan-out dependencies support only .Succeeded, .AnySucceeded, .AllFailed, .Failed, "
                    ".Skipped, .Omitted, or .Errored",
                )
                return None
            for index, name in enumerate(expanded_names[token.task]):
                expanded.append(DependsToken(kind="status", task=name, phase=phase))
                if index:
                    expanded.append(DependsToken(kind=operator))
        return tuple(expanded)

    def check(self, manifest: Mapping[str, Any]) -> Plan | None:
        manifest = self.keys(manifest, _WORKFLOW_KEYS, "workflow")
        if manifest.get("kind", "Workflow") != "Workflow":
            self.issue("kind", f"only kind Workflow can run locally, got {manifest['kind']!r}")
        self.keys(manifest.get("metadata", {}), _METADATA_KEYS, "metadata")
        spec = self.keys(manifest.get("spec", {}), _SPEC_KEYS, "spec")
        active_deadline_seconds = None
        if "activeDeadlineSeconds" in spec:
            value = spec["activeDeadlineSeconds"]
            if type(value) is not int or value <= 0:
                self.issue("spec.activeDeadlineSeconds", "expected a positive integer number of seconds")
            else:
                active_deadline_seconds = value

        workflow_parameters = self.workflow_parameters(spec.get("arguments", {}))
        self.globals = set(workflow_parameters)
        for index, template in enumerate(spec.get("templates", [])):
            name = template.get("name") if isinstance(template, Mapping) else None
            if not isinstance(name, str):
                self.issue(f"spec.templates[{index}]", "template has no name")
            elif name in self.templates:
                self.issue(f"spec.templates[{name}]", "duplicate template name")
            else:
                self.templates[name] = dict(template)

        entrypoint = spec.get("entrypoint")
        if not isinstance(entrypoint, str):
            self.issue("spec.entrypoint", "workflow has no entrypoint")
            return None
        if entrypoint not in self.templates:
            self.issue("spec.entrypoint", f"entrypoint template {entrypoint!r} does not exist")
            return None

        kind = self.template_kind(entrypoint)
        if kind is None:
            return None
        if kind in _EXECUTABLE_KINDS:
            executable = self.executable(entrypoint)
            if executable is None:
                return None
            self.check_unbound_executable(executable)
            root = _executable_graph(executable)
        else:
            root = self.graph(entrypoint, [])
            if root.output_parameters:
                self.issue(f"spec.templates[{entrypoint}].outputs", "entrypoint graph outputs are not supported")
        on_exit = None
        on_exit_name = spec.get("onExit")
        if on_exit_name is not None:
            if not isinstance(on_exit_name, str):
                self.issue("spec.onExit", "expected a template name")
            elif on_exit_name not in self.templates:
                self.issue("spec.onExit", f"template {on_exit_name!r} does not exist")
            else:
                try:
                    on_exit_kind = self.template_kind(on_exit_name)
                    self.allow_workflow_status = on_exit_kind in {"dag", "steps"}
                    if on_exit_kind in _EXECUTABLE_KINDS:
                        on_exit_executable = self.executable(on_exit_name)
                        if on_exit_executable is not None:
                            self.check_unbound_executable(on_exit_executable)
                            on_exit = _executable_graph(on_exit_executable)
                    elif on_exit_kind is not None:
                        on_exit = self.graph(on_exit_name, [])
                        if on_exit.output_parameters:
                            self.issue(
                                f"spec.templates[{on_exit_name}].outputs", "onExit graph outputs are not supported"
                            )
                finally:
                    self.allow_workflow_status = False
        executables = {name: executable for name, executable in self.executables.items() if executable is not None}
        if not self.issues and any(isinstance(executable, ContainerTemplate) for executable in executables.values()):
            self.check_task_directories(root, reserve_on_exit=on_exit is not None)
            for graph in self.graphs.values():
                if graph is not root:
                    self.check_task_directories(graph)
            if on_exit is not None and on_exit.kind in _EXECUTABLE_KINDS:
                self.check_task_directories(on_exit)
        return Plan(
            entrypoint=entrypoint,
            workflow_parameters=workflow_parameters,
            root=root,
            graphs=dict(self.graphs),
            executables=executables,
            active_deadline_seconds=active_deadline_seconds,
            on_exit=on_exit,
        )

    def check_task_directories(self, graph: GraphTemplate, *, reserve_on_exit: bool = False) -> None:
        """Prevent executable workspace aliases on hosts with case-insensitive paths."""
        seen = {"onexit"} if reserve_on_exit else set()
        for node in graph.nodes.values():
            name = node.name
            location = f"spec.templates[{graph.name}]"
            if graph.kind not in _EXECUTABLE_KINDS:
                section = "dag.tasks" if graph.kind == "dag" else "steps"
                location = f"{location}.{section}[{name}]"
            base, _, _ = name.partition("[")
            if not _TASK_NAME.fullmatch(base) or _artifact_path_parts(base) is None:
                self.issue(f"{location}.name", "expected a portable task directory name")
                continue
            # Dynamic fan-out never creates a directory for the unexpanded node.
            folded = name.casefold() + ("[0]" if node.is_dynamic_fanout else "")
            if folded in seen:
                self.issue(f"{location}.name", "task directory conflicts with another task or the onExit scope")
            seen.add(folded)

    def graph(self, name: str, stack: list[str]) -> GraphTemplate:
        """Check the DAG or Steps template `name` and every template it calls.

        `stack` holds the DAG and Steps templates that lead to this one, to detect recursion.
        Each template is checked once, however many tasks call it.
        """
        if name in self.graphs:
            return self.graphs[name]
        template = self.templates[name]
        kind = self.kinds[name]
        location = f"spec.templates[{name}]"
        if "activeDeadlineSeconds" in template:
            self.issue(
                f"{location}.activeDeadlineSeconds",
                "activeDeadlineSeconds is supported only on Script or Container templates",
            )
        if "timeout" in template:
            self.issue(f"{location}.timeout", "timeout is supported only on Script or Container templates")
        if "pendingTimeout" in template:
            self.issue(
                f"{location}.pendingTimeout",
                "pendingTimeout is supported only on Script or Container templates",
            )
        raw_inputs = self.keys(template.get("inputs", {}), _INPUTS_KEYS, f"{location}.inputs")
        inputs = self.inputs(raw_inputs, location)
        stack = [*stack, name]
        step_locations: dict[str, str] = {}
        if kind == "dag":
            dag = self.keys(template["dag"], _DAG_KEYS, f"{location}.dag")
            # Hera writes failFast both on the DAG and on the template; the two must agree.
            if "failFast" in dag and "failFast" in template and dag["failFast"] != template["failFast"]:
                self.issue(f"{location}.failFast", "template failFast does not match dag.failFast")
            fail_fast = dag.get("failFast", template.get("failFast", True))
            if not isinstance(fail_fast, bool):
                self.issue(f"{location}.dag.failFast", "expected a boolean")
                fail_fast = True
            nodes = self.dag_nodes(dag.get("tasks", []), f"{location}.dag")
            prefix: Literal["tasks", "steps"] = "tasks"
        else:
            # A Steps template runs every step in a group, then stops after a group with a failure.
            # Fail-fast off plus "each step depends on the whole previous group" gives that behavior.
            fail_fast = False
            nodes = self.step_nodes(template["steps"], f"{location}.steps", step_locations)
            prefix = "steps"

        has_cycle = self.check_cycles(nodes, location)
        ancestors = {node: set(nodes) for node in nodes} if has_cycle else _ancestors(nodes)
        graph_nodes = {node.name for node in nodes.values() if self.template_kind(node.template) in ("dag", "steps")}
        parameter_sources: dict[str, Node | None] = {}
        for node in nodes.values():
            source, indexed, _ = node.name.partition("[")
            parameter_sources[source] = None if indexed or node.is_dynamic_fanout else node
        input_names = {p.name for p in inputs}
        callees: dict[str, GraphTemplate | ScriptTemplate | ContainerTemplate] = {}
        for node in nodes.values():
            node_location = f"{location}.{'dag.tasks' if kind == 'dag' else 'steps'}[{node.name}]"
            artifact_location = step_locations.get(node.name, f"{location}.dag.tasks[{node.name.partition('[')[0]}]")
            if node.template not in self.templates:
                self.issue(f"{node_location}.template", f"template {node.template!r} does not exist")
                continue
            callee_kind = self.template_kind(node.template)
            if callee_kind not in _EXECUTABLE_KINDS and (node.item is not None or node.is_dynamic_fanout):
                self.issue(node_location, "fan-out is supported only for Script or Container templates")
            if callee_kind in _EXECUTABLE_KINDS:
                executable = self.executable(node.template)
                if executable is not None:
                    callees[node.name] = executable
                    self.check_artifact_bindings(
                        executable, node, nodes, ancestors[node.name], artifact_location, prefix
                    )
            elif callee_kind is not None and node.template in stack:
                cycle = " -> ".join([*stack[stack.index(node.template) :], node.template])
                self.issue(
                    f"{node_location}.template",
                    f"template recursion: {cycle}; recursive templates are not supported",
                )
                continue
            elif callee_kind is not None:
                callees[node.name] = self.graph(node.template, stack)

        for node_name, callee in callees.items():
            node = nodes[node_name]
            node_location = f"{location}.{'dag.tasks' if kind == 'dag' else 'steps'}[{node.name}]"
            self.check_binding(node.template, callee.inputs, node, node_location)
            for argument, value in node.arguments.items():
                self.check_references(
                    value,
                    f"{node_location}.arguments.parameters[{argument}]",
                    inputs=input_names,
                    prefix=prefix,
                    results=ancestors[node.name],
                    graph_nodes=graph_nodes,
                    item=node.item,
                    allow_dynamic_item=node.is_dynamic_fanout,
                    parameter_sources=parameter_sources,
                )
            if node.with_param_from is not None:
                self.check_references(
                    f"{{{{{prefix}.{node.with_param_from}.outputs.result}}}}",
                    f"{node_location}.withParam",
                    inputs=input_names,
                    prefix=prefix,
                    results=ancestors[node.name],
                    graph_nodes=graph_nodes,
                )
            if node.with_param_input is not None:
                self.check_references(
                    f"{{{{inputs.parameters.{node.with_param_input}}}}}",
                    f"{node_location}.withParam",
                    inputs=input_names,
                    prefix=prefix,
                    results=ancestors[node.name],
                    graph_nodes=graph_nodes,
                )
            if node.with_param_parameter is not None:
                self.check_references(
                    f"{{{{workflow.parameters.{node.with_param_parameter}}}}}",
                    f"{node_location}.withParam",
                    inputs=input_names,
                    prefix=prefix,
                    results=ancestors[node.name],
                    graph_nodes=graph_nodes,
                )
            if node.with_sequence_sources is not None:
                for field, source_task in node.with_sequence_sources.items():
                    self.check_references(
                        f"{{{{{prefix}.{source_task}.outputs.result}}}}",
                        f"{node_location}.withSequence.{field}",
                        inputs=input_names,
                        prefix=prefix,
                        results=ancestors[node.name],
                        graph_nodes=graph_nodes,
                    )
            if node.with_sequence_parameters is not None:
                for field, parameter in node.with_sequence_parameters.items():
                    self.check_references(
                        f"{{{{workflow.parameters.{parameter}}}}}",
                        f"{node_location}.withSequence.{field}",
                        inputs=input_names,
                        prefix=prefix,
                        results=ancestors[node.name],
                        graph_nodes=graph_nodes,
                    )
            if node.with_sequence_inputs is not None:
                for field, parameter in node.with_sequence_inputs.items():
                    self.check_references(
                        f"{{{{inputs.parameters.{parameter}}}}}",
                        f"{node_location}.withSequence.{field}",
                        inputs=input_names,
                        prefix=prefix,
                        results=ancestors[node.name],
                        graph_nodes=graph_nodes,
                    )
            if node.with_sequence_format_parameter is not None:
                self.check_references(
                    f"{{{{workflow.parameters.{node.with_sequence_format_parameter}}}}}",
                    f"{node_location}.withSequence.format",
                    inputs=input_names,
                    prefix=prefix,
                    results=ancestors[node.name],
                    graph_nodes=graph_nodes,
                )
            if node.with_sequence_format_source is not None:
                self.check_references(
                    f"{{{{{prefix}.{node.with_sequence_format_source}.outputs.result}}}}",
                    f"{node_location}.withSequence.format",
                    inputs=input_names,
                    prefix=prefix,
                    results=ancestors[node.name],
                    graph_nodes=graph_nodes,
                )
            if node.with_sequence_format_input is not None:
                self.check_references(
                    f"{{{{inputs.parameters.{node.with_sequence_format_input}}}}}",
                    f"{node_location}.withSequence.format",
                    inputs=input_names,
                    prefix=prefix,
                    results=ancestors[node.name],
                    graph_nodes=graph_nodes,
                )
            if node.when is not None:
                if isinstance(callee, GraphTemplate):
                    self.issue(
                        f"{node_location}.when", "when conditions are supported only on Script or Container tasks"
                    )
                self.check_references(
                    "{{" + node.when.reference + "}}",
                    f"{node_location}.when",
                    inputs=input_names,
                    prefix=prefix,
                    results=ancestors[node.name],
                    graph_nodes=graph_nodes,
                    item=node.item,
                    allow_dynamic_item=node.is_dynamic_fanout,
                )

        output_parameters = (
            self.graph_output_parameters(template["outputs"], f"{location}.outputs", parameter_sources, prefix)
            if "outputs" in template
            else {}
        )
        graph = GraphTemplate(
            name=name,
            kind=cast(Literal["dag", "steps"], kind),
            reference_prefix=prefix,
            fail_fast=fail_fast,
            inputs=inputs,
            nodes=nodes,
            output_parameters=output_parameters,
        )
        self.graphs[name] = graph
        return graph

    def graph_output_parameters(
        self, raw: Any, location: str, sources: dict[str, Node | None], prefix: Literal["tasks", "steps"]
    ) -> dict[str, tuple[str, str]]:
        declarations = self.keys(raw, {"parameters"}, location).get("parameters", [])
        if not isinstance(declarations, list):
            self.issue(f"{location}.parameters", "expected a list of output parameter declarations")
            return {}
        result: dict[str, tuple[str, str]] = {}
        names: set[str] = set()
        for index, raw_declaration in enumerate(declarations):
            item = f"{location}.parameters[{index}]"
            declaration = self.keys(raw_declaration, _OUTPUT_PARAMETER_KEYS, item)
            name = declaration.get("name")
            if not isinstance(name, str) or not re.fullmatch(templating.PARAMETER_NAME, name):
                self.issue(f"{item}.name", "expected a valid output parameter name")
                continue
            if name in names:
                self.issue(f"{item}.name", f"duplicate output parameter name {name!r}")
                continue
            names.add(name)
            if "description" in declaration and not isinstance(declaration["description"], str):
                self.issue(f"{item}.description", "expected a string")
            value = self.keys(declaration.get("valueFrom", {}), {"parameter"}, f"{item}.valueFrom").get("parameter")
            tag = value.strip() if isinstance(value, str) else ""
            reference = templating.classify(tag[2:-2].strip()) if tag.startswith("{{") and tag.endswith("}}") else None
            source_location = f"{item}.valueFrom.parameter"
            if reference is None or len(reference) != 4 or reference[0] != prefix:
                self.issue(
                    source_location,
                    f"expected an exact {{{{{prefix}.<name>.outputs.parameters.<name>}}}} reference",
                )
                continue
            self.check_output_parameter_reference(reference[1], reference[3], sources, None, source_location, prefix)
            result[name] = (reference[1], reference[3])
        return result

    def workflow_parameters(self, arguments: Any) -> dict[str, str | None]:
        arguments = self.keys(arguments, _ARGUMENTS_KEYS, "spec.arguments")
        parameters: dict[str, str | None] = {}
        for index, parameter in enumerate(arguments.get("parameters", [])):
            location = f"spec.arguments.parameters[{index}]"
            parameter = self.keys(parameter, _ARGUMENT_PARAMETER_KEYS, location)
            name = parameter.get("name")
            if not isinstance(name, str):
                self.issue(location, "parameter has no name")
                continue
            value = parameter.get("value")
            parameters[name] = None if value is None else _as_string(value)
        return parameters

    def template_kind(self, name: str) -> _TemplateKind | None:
        """Return the type of template `name`, reporting its issues the first time; `None` if it cannot run."""
        if name in self.kinds:
            return self.kinds[name]
        template = self.templates.get(name)
        if template is None:
            return None
        location = f"spec.templates[{name}]"
        types = [key for key in template if key in _TEMPLATE_TYPES]
        kind: _TemplateKind | None = None
        if len(types) != 1:
            self.issue(location, f"expected exactly one template type, found {types or 'none'}")
        elif types[0] not in _SUPPORTED_TYPES and not (types[0] == "container" and self.allow_containers):
            self.issue(f"{location}.{types[0]}", f"{types[0]} templates are not supported by the local runner")
        else:
            kind = cast(_TemplateKind, types[0])
            allowed = _TEMPLATE_KEYS | {kind, "outputs"} | ({"failFast"} if kind == "dag" else set())
            if kind in _EXECUTABLE_KINDS:
                allowed.add("retryStrategy")
            self.keys(template, allowed, location)
        self.kinds[name] = kind
        return kind

    def inputs(self, inputs: dict[str, Any], location: str) -> tuple[InputParameter, ...]:
        result: list[InputParameter] = []
        for index, parameter in enumerate(inputs.get("parameters", [])):
            parameter_location = f"{location}.inputs.parameters[{index}]"
            parameter = self.keys(parameter, _INPUT_PARAMETER_KEYS, parameter_location)
            name = parameter.get("name")
            if not isinstance(name, str):
                self.issue(parameter_location, "parameter has no name")
                continue
            if "value" in parameter:
                self.issue(f"{parameter_location}.value", "fixed input values are not supported yet")
            default = parameter.get("default")
            result.append(InputParameter(name=name, default=None if default is None else _as_string(default)))
        return tuple(result)

    def artifact_specs(
        self,
        value: Any,
        location: str,
        paths: dict[tuple[str, ...], str],
        *,
        container: bool,
    ) -> tuple[ArtifactSpec, ...]:
        if not isinstance(value, list):
            self.issue(location, "expected a list of artifact declarations")
            return ()
        result: list[ArtifactSpec] = []
        names: set[str] = set()
        for index, declaration in enumerate(value):
            item_location = f"{location}[{index}]"
            previous_issue_count = len(self.issues)
            declaration = self.keys(declaration, _ARTIFACT_DECLARATION_KEYS, item_location)
            name = declaration.get("name")
            if not isinstance(name, str) or not _TASK_NAME.fullmatch(name):
                self.issue(f"{item_location}.name", "expected an artifact name containing letters, digits, _ or -")
            elif name in names:
                self.issue(f"{item_location}.name", f"duplicate artifact name {name!r}")
            else:
                names.add(name)
            path = self.workspace_path(
                declaration.get("path"), f"{item_location}.path", paths, "artifact", container=container
            )
            if path is None:
                continue
            if isinstance(name, str) and len(self.issues) == previous_issue_count:
                result.append(ArtifactSpec(name=name, path=path))
        return tuple(result)

    def workspace_path(
        self,
        path: object,
        location: str,
        paths: dict[tuple[str, ...], str],
        kind: Literal["artifact", "parameter"],
        *,
        container: bool = False,
    ) -> str | None:
        absolute = isinstance(path, str) and path.startswith("/")
        if absolute and not container:
            self.issue(location, "absolute paths are supported only for Docker file artifacts")
            return None
        if not isinstance(path, str) or (parts := _artifact_path_parts(path[1:] if absolute else path)) is None:
            self.issue(location, f"expected a portable normalized POSIX {kind} path")
            return None
        if absolute:
            if parts[0] in {"dev", "proc", "sys", "workspace"}:
                self.issue(location, "absolute Docker artifact paths cannot target /dev, /proc, /sys, or /workspace")
                return None
            parts = ("/", *parts)
        elif parts[0] in {"script.py", "inputs.json"}:
            self.issue(location, "path overlaps a local runner execution file")
            return None
        for other, other_path in paths.items():
            common = min(len(parts), len(other))
            if parts[:common] == other[:common]:
                self.issue(location, f"{kind} path overlaps {other_path!r}")
                return None
        paths[parts] = path
        return path

    def output_parameter_specs(
        self, value: Any, location: str, paths: dict[tuple[str, ...], str], *, runner: bool
    ) -> tuple[OutputParameter, ...]:
        if not isinstance(value, list):
            self.issue(location, "expected a list of output parameter declarations")
            return ()
        result: list[OutputParameter] = []
        names: set[str] = set()
        for index, raw in enumerate(value):
            item_location = f"{location}[{index}]"
            previous_issue_count = len(self.issues)
            declaration = self.keys(raw, _OUTPUT_PARAMETER_KEYS, item_location)
            name = declaration.get("name")
            if not isinstance(name, str) or not re.fullmatch(templating.PARAMETER_NAME, name):
                self.issue(f"{item_location}.name", "expected a valid output parameter name")
                continue
            if name in names:
                self.issue(f"{item_location}.name", f"duplicate output parameter name {name!r}")
            names.add(name)
            if "description" in declaration and not isinstance(declaration["description"], str):
                self.issue(f"{item_location}.description", "expected a string")
            value_from = self.keys(declaration.get("valueFrom", {}), {"path"}, f"{item_location}.valueFrom")
            path = value_from.get("path")
            path_location = f"{item_location}.valueFrom.path"
            if runner:
                expected = f"{constructors.HERA_OUTPUTS_DIRECTORY}/parameters/{name}"
                if path != expected:
                    self.issue(path_location, f"expected Hera's default output parameter path {expected!r}")
                    continue
                path = f"{constructors.LOCAL_OUTPUTS_DIRECTORY}/parameters/{name}"
            path = self.workspace_path(path, path_location, paths, "parameter")
            if path is not None and len(self.issues) == previous_issue_count:
                result.append(OutputParameter(name=name, path=path))
        return tuple(result)

    def executable_io(
        self, template: dict[str, Any], raw_inputs: dict[str, Any], location: str, *, runner: bool, container: bool
    ) -> tuple[tuple[ArtifactSpec, ...], tuple[ArtifactSpec, ...], tuple[OutputParameter, ...]]:
        paths: dict[tuple[str, ...], str] = {}
        inputs = self.artifact_specs(
            raw_inputs.get("artifacts", []), f"{location}.inputs.artifacts", paths, container=container
        )
        outputs_location = f"{location}.outputs"
        raw_outputs = template.get("outputs", {})
        outputs = self.keys(raw_outputs, {"artifacts", "parameters"}, outputs_location)
        artifacts = self.artifact_specs(
            outputs.get("artifacts", []), f"{outputs_location}.artifacts", paths, container=container
        )
        if "outputs" in template and isinstance(raw_outputs, Mapping) and not outputs:
            self.issue(outputs_location, "expected artifact or output parameter declarations")
        parameters = self.output_parameter_specs(
            outputs.get("parameters", []), f"{outputs_location}.parameters", paths, runner=runner
        )
        return inputs, artifacts, parameters

    def check_unbound_executable(self, executable: ScriptTemplate | ContainerTemplate) -> None:
        name = executable.name
        if (
            isinstance(executable, ContainerTemplate) or executable.output_artifacts or executable.output_parameters
        ) and (not _TASK_NAME.fullmatch(name) or _artifact_path_parts(name) is None):
            self.issue(f"spec.templates[{name}].name", "expected a portable standalone task directory name")
        for item in executable.input_artifacts:
            self.issue(
                f"spec.templates[{name}].inputs.artifacts[{item.name}]",
                "an executable entrypoint or onExit template cannot bind input artifacts",
            )

    def executable(self, name: str) -> ScriptTemplate | ContainerTemplate | None:
        """Check a Script or Container template once and return it if it can run."""
        if name not in self.executables:
            self.executables[name] = self.check_executable(name)
        return self.executables[name]

    def check_executable(self, name: str) -> ScriptTemplate | ContainerTemplate | None:
        template = self.templates[name]
        location = f"spec.templates[{name}]"
        kind = cast(_ExecutableKind, self.kinds[name])
        active_deadline_seconds = None
        if "activeDeadlineSeconds" in template:
            value = template["activeDeadlineSeconds"]
            if type(value) is not int or value <= 0:
                self.issue(f"{location}.activeDeadlineSeconds", "expected a positive integer number of seconds")
            else:
                active_deadline_seconds = value
        pending_timeout_seconds = None
        if "pendingTimeout" in template:
            pending_timeout_seconds = _template_timeout_seconds(template["pendingTimeout"])
            if pending_timeout_seconds is None:
                self.issue(f"{location}.pendingTimeout", "expected a positive duration string with units")
        timeout_seconds = None
        if "timeout" in template:
            timeout_seconds = _template_timeout_seconds(template["timeout"])
            if timeout_seconds is None:
                self.issue(f"{location}.timeout", "expected a positive duration string with units")
        retry_limit = 0
        retry_backoff = None
        retry_policy: _RetryPolicy = "OnFailure"
        if "retryStrategy" in template:
            retry_strategy = self.keys(template["retryStrategy"], _RETRY_STRATEGY_KEYS, f"{location}.retryStrategy")
            if "limit" not in retry_strategy:
                self.issue(f"{location}.retryStrategy.limit", "an explicit limit is required for bounded local retries")
            parsed_retry_limit = _retry_limit(retry_strategy.get("limit", 0))
            if parsed_retry_limit is None:
                self.issue(
                    f"{location}.retryStrategy.limit",
                    f"expected a non-negative integer no greater than {_MAX_RETRY_LIMIT}",
                )
            else:
                retry_limit = parsed_retry_limit
            if "retryPolicy" in retry_strategy:
                parsed_retry_policy = _retry_policy(retry_strategy["retryPolicy"])
                if parsed_retry_policy is None:
                    self.issue(
                        f"{location}.retryStrategy.retryPolicy",
                        "expected Always, OnError, or OnFailure; OnTransientError is not supported",
                    )
                else:
                    retry_policy = parsed_retry_policy
            if "backoff" in retry_strategy:
                backoff_location = f"{location}.retryStrategy.backoff"
                raw_backoff = self.keys(retry_strategy["backoff"], _RETRY_BACKOFF_KEYS, backoff_location)
                duration = _retry_duration_seconds(raw_backoff.get("duration"))
                factor = _retry_factor(raw_backoff.get("factor", 1))
                cap = _retry_duration_seconds(raw_backoff["cap"]) if "cap" in raw_backoff else None
                max_duration = (
                    _retry_duration_seconds(raw_backoff["maxDuration"]) if "maxDuration" in raw_backoff else None
                )
                if duration is None:
                    self.issue(f"{backoff_location}.duration", "expected a non-negative Argo duration string")
                if factor is None:
                    self.issue(f"{backoff_location}.factor", "expected a non-negative 32-bit integer")
                if "cap" in raw_backoff and cap is None:
                    self.issue(f"{backoff_location}.cap", "expected a non-negative Argo duration string")
                if "maxDuration" in raw_backoff and max_duration is None:
                    self.issue(f"{backoff_location}.maxDuration", "expected a non-negative Argo duration string")
                if cap is None and max_duration is None:
                    self.issue(backoff_location, "specify cap or maxDuration to bound retry delays")
                if duration is not None and factor is not None and (cap is not None or max_duration is not None):
                    retry_backoff = RetryBackoff(
                        duration_seconds=duration,
                        factor=max(1, factor),
                        cap_seconds=cap,
                        max_duration_seconds=max_duration,
                    )
        config = self.keys(template[kind], _SCRIPT_KEYS if kind == "script" else _CONTAINER_KEYS, f"{location}.{kind}")
        raw_inputs = self.keys(template.get("inputs", {}), _INPUTS_KEYS | {"artifacts"}, f"{location}.inputs")
        inputs = self.inputs(raw_inputs, location)
        source = config.get("source")
        entrypoint = (
            self.check_runner_entrypoint(config["args"], source, location)
            if kind == "script" and "args" in config and isinstance(source, str)
            else None
        )
        runner = entrypoint is not None
        input_artifacts, output_artifacts, output_parameters = self.executable_io(
            template, raw_inputs, location, runner=runner, container=kind == "container"
        )
        fields: dict[str, Any] = {
            "name": name,
            "inputs": inputs,
            "input_artifacts": input_artifacts,
            "output_artifacts": output_artifacts,
            "output_parameters": output_parameters,
            "active_deadline_seconds": active_deadline_seconds,
            "timeout_seconds": timeout_seconds,
            "pending_timeout_seconds": pending_timeout_seconds,
            "retry_limit": retry_limit,
            "retry_backoff": retry_backoff,
            "retry_policy": retry_policy,
        }
        if kind == "container":
            return self.check_container(config, f"{location}.container", fields)

        command = config.get("command", ["python"])
        if command not in _PYTHON_COMMANDS:
            self.issue(f"{location}.script.command", f"only Python scripts can run locally, got command {command!r}")
        if runner and command in _PYTHON_COMMANDS and output_parameters:
            expected_env = [{"name": constructors.OUTPUTS_ENV, "value": constructors.HERA_OUTPUTS_DIRECTORY}]
            if config.get("env") != expected_env:
                self.issue(
                    f"{location}.script.env", f"expected only Hera's default output environment {expected_env!r}"
                )
        elif "env" in config:
            self.issue(f"{location}.script.env", "field is not supported by the local runner")
        if not isinstance(source, str):
            self.issue(f"{location}.script.source", "script has no source")
            return None
        if "args" in config and not runner:
            return None
        if not runner:
            self.check_inline_source(name, source, inputs, location)
        return ScriptTemplate(image=config.get("image"), source=source, entrypoint=entrypoint, **fields)

    def check_container(
        self, config: dict[str, Any], location: str, fields: dict[str, Any]
    ) -> ContainerTemplate | None:
        before = len(self.issues)
        image = config.get("image")
        if (
            not isinstance(image, str)
            or (match := _IMAGE_REFERENCE.fullmatch(image)) is None
            or len(match["path"]) > 255
            or _BARE_IMAGE_ID.fullmatch(image)
        ):
            self.issue(f"{location}.image", "expected a static Docker image reference (repository[:tag][@digest])")

        command = config.get("command")
        if not isinstance(command, list) or not command:
            self.issue(f"{location}.command", "expected a nonempty array with an explicit executable first")
        else:
            for index, part in enumerate(command):
                if (
                    not isinstance(part, str)
                    or _INVALID_ARGV_CHARACTER.search(part)
                    or "{{" in part
                    or "}}" in part
                    or (index == 0 and (not part.strip() or part.rsplit("/", 1)[-1] in {"", ".", ".."}))
                ):
                    self.issue(f"{location}.command[{index}]", "expected a static command element and executable first")

        args = config.get("args", [])
        if not isinstance(args, list):
            self.issue(f"{location}.args", "expected an array of strings")
        else:
            input_names = {parameter.name for parameter in fields["inputs"]}
            for index, arg in enumerate(args):
                arg_location = f"{location}.args[{index}]"
                if not isinstance(arg, str) or _INVALID_ARGV_CHARACTER.search(arg):
                    self.issue(arg_location, "expected a string without NUL or invalid Unicode")
                    continue
                self.check_references(
                    arg,
                    arg_location,
                    inputs=input_names,
                    prefix=None,
                    results=set(),
                    graph_nodes=set(),
                    simple_parameters_only=True,
                )
        if len(self.issues) != before:
            return None
        assert isinstance(image, str) and isinstance(command, list) and isinstance(args, list)
        return ContainerTemplate(image=image, command=tuple(command), args=tuple(args), **fields)

    def check_inline_source(self, name: str, source: str, inputs: tuple[InputParameter, ...], location: str) -> None:
        try:
            compile(source, f"<template {name}>", "exec")
        except SyntaxError as error:
            hint = ""
            if "'return' outside function" in str(error):
                hint = (
                    "; Hera inline scripts cannot return a value, so this also fails in Argo."
                    ' Print the result instead, or use @script(constructor="runner"), which prints the return value.'
                )
            self.issue(f"{location}.script.source", f"source does not compile: {error.msg} (line {error.lineno}){hint}")
        self.check_references(
            source,
            f"{location}.script.source",
            inputs={p.name for p in inputs},
            prefix=None,
            results=set(),
            graph_nodes=set(),
        )

    def check_runner_entrypoint(self, args: Any, source: str, location: str) -> str | None:
        entrypoint = constructors.runner_entrypoint(args)
        if entrypoint is None:
            self.issue(
                f"{location}.script.args",
                "only the args that Hera's runner constructor writes"
                f" (-m {constructors.RUNNER_MODULE} -e <module>:<function>) are supported",
            )
            return None
        if source.strip() != constructors.RUNNER_SOURCE:
            self.issue(
                f"{location}.script.source", f"a Hera runner script must have source {constructors.RUNNER_SOURCE!r}"
            )
            return None
        return entrypoint

    def arguments(
        self, value: Any, location: str, prefix: Literal["tasks", "steps"], template: str
    ) -> tuple[dict[str, str], dict[str, ArtifactReference]]:
        arguments = self.keys(value, _ARGUMENTS_KEYS | {"artifacts"}, location)
        if "artifacts" in arguments and self.template_kind(template) in {"dag", "steps"}:
            self.issue(f"{location}.artifacts", "artifact arguments require a Script or Container template")
        result: dict[str, str] = {}
        for index, parameter in enumerate(arguments.get("parameters", [])):
            parameter_location = f"{location}.parameters[{index}]"
            parameter = self.keys(parameter, _ARGUMENT_PARAMETER_KEYS, parameter_location)
            name = parameter.get("name")
            if not isinstance(name, str):
                self.issue(parameter_location, "parameter has no name")
                continue
            if "value" not in parameter:
                self.issue(parameter_location, "argument has no value")
                continue
            result[name] = _as_string(parameter["value"])
        return result, self.artifact_arguments(arguments.get("artifacts", []), f"{location}.artifacts", prefix)

    def artifact_arguments(
        self, value: Any, location: str, prefix: Literal["tasks", "steps"]
    ) -> dict[str, ArtifactReference]:
        if not isinstance(value, list):
            self.issue(location, "expected a list of artifact arguments")
            return {}
        result: dict[str, ArtifactReference] = {}
        names: set[str] = set()
        for index, argument in enumerate(value):
            item_location = f"{location}[{index}]"
            argument = self.keys(argument, _ARTIFACT_ARGUMENT_KEYS, item_location)
            name = argument.get("name")
            if not isinstance(name, str) or not _TASK_NAME.fullmatch(name):
                self.issue(f"{item_location}.name", "expected an artifact name containing letters, digits, _ or -")
                continue
            if name in names:
                self.issue(f"{item_location}.name", f"duplicate artifact argument {name!r}")
                continue
            names.add(name)
            source = argument.get("from")
            match = _ARTIFACT_REFERENCE.fullmatch(source) if isinstance(source, str) else None
            if match is None or match[1] != prefix:
                self.issue(
                    f"{item_location}.from",
                    f"expected an exact {{{{{prefix}.<name>.outputs.artifacts.<name>}}}} reference",
                )
                continue
            result[name] = ArtifactReference(task=match[2], artifact=match[3])
        return result

    def check_artifact_fanout(self, raw: dict[str, Any], location: str) -> None:
        field = next((field for field in _FANOUT_FIELDS if field in raw), None)
        if field is None:
            return
        arguments = raw.get("arguments")
        template = raw.get("template")
        has_artifacts = isinstance(arguments, Mapping) and "artifacts" in arguments and arguments["artifacts"] != []
        if not has_artifacts and isinstance(template, str):
            callee = self.templates.get(template, {})
            has_artifacts = any(
                isinstance(fields, Mapping) and "artifacts" in fields and fields["artifacts"] != []
                for fields in (callee.get("inputs"), callee.get("outputs"))
            )
        if has_artifacts:
            self.issue(f"{location}.{field}", "fan-out tasks and steps cannot consume or produce artifacts")

    def continue_on(self, value: Any, location: str) -> tuple[bool, bool]:
        fields = self.keys(value, _CONTINUE_ON_KEYS, location)
        failed = fields.get("failed", False)
        error = fields.get("error", False)
        if type(failed) is not bool:
            self.issue(f"{location}.failed", "expected a boolean")
            failed = False
        if type(error) is not bool:
            self.issue(f"{location}.error", "expected a boolean")
            error = False
        return failed, error

    def dag_nodes(self, tasks: Any, location: str) -> dict[str, Node]:
        nodes: dict[str, Node] = {}
        raw: dict[str, dict[str, Any]] = {}
        for index, task in enumerate(tasks):
            name = task.get("name") if isinstance(task, Mapping) else None
            task_location = f"{location}.tasks[{name if isinstance(name, str) else index}]"
            task = self.keys(task, _TASK_KEYS, task_location)
            if not isinstance(name, str) or not _TASK_NAME.fullmatch(name):
                self.issue(task_location, f"invalid task name {name!r}")
                continue
            if name in raw:
                self.issue(f"{location}.tasks[{name}]", "duplicate task name")
                continue
            raw[name] = task

        expanded_names = {name: [name] for name in raw}
        fanout_items: dict[str, list[Any]] = {}
        dynamic_fanouts: dict[str, _fanout.DynamicFields] = {}
        for name, task in raw.items():
            task_location = f"{location}.tasks[{name}]"
            self.check_artifact_fanout(task, task_location)
            fanout = _fanout.normalize_fanout(task, prefix="tasks", location=task_location, issue=self.issue)
            if fanout is None:
                continue
            if fanout.dynamic is not None:
                dynamic_fanouts[name] = fanout.dynamic
                continue
            items = fanout.items
            if items is None:
                continue
            if not items:
                self.issue(f"{task_location}.{fanout.field}", "DAG fan-out lists must not be empty")
                continue
            fanout_items[name] = items
            expanded_names[name] = [f"{name}[{index}]" for index in range(len(items))]

        fanout_names = set(fanout_items)
        dynamic_fanout_names = set(dynamic_fanouts)
        for name, task in raw.items():
            task_location = f"{location}.tasks[{name}]"
            template = str(task.get("template"))
            arguments, artifact_arguments = self.arguments(
                task.get("arguments", {}), f"{task_location}.arguments", "tasks", template
            )
            continue_on_failed, continue_on_error = self.continue_on(
                task.get("continueOn", {}), f"{task_location}.continueOn"
            )
            when = None
            if "when" in task:
                when = _parse_when(
                    task["when"],
                    workflow_status_values=("Succeeded", "Failed", "Error")
                    if self.allow_workflow_status
                    else ("Running",),
                )
                if when is None:
                    self.issue(
                        f"{task_location}.when",
                        "task outputs, workflow/input parameters, item values, and workflow.status in allowed contexts"
                        " with == or != comparisons against a string literal are supported, including whole expression"
                        " tags for parameter comparisons",
                    )

            raw_dependencies: set[str] = set()
            depends = None
            if "depends" in task and "dependencies" in task:
                self.issue(task_location, "use either depends or dependencies, not both")
            if "depends" in task:
                parsed_depends = _parse_depends(task["depends"])
                if parsed_depends is None:
                    self.issue(
                        f"{task_location}.depends",
                        f"unsupported depends expression {task['depends']!r};"
                        " supported terms are task names, .Succeeded, .Failed, .Skipped, .Omitted, .Errored,"
                        " .AnySucceeded, and .AllFailed, joined with &&, ||, and parentheses",
                    )
                else:
                    raw_dependencies.update(
                        token.task for token in parsed_depends if token.kind == "status" and token.task
                    )
                    depends = self.expand_fanout_depends(
                        parsed_depends,
                        fanout_names,
                        dynamic_fanout_names,
                        expanded_names,
                        f"{task_location}.depends",
                    )
            if "dependencies" in task:
                raw_dependencies.update(task["dependencies"])

            dependencies: set[str] = set()
            for dependency in sorted(raw_dependencies):
                if dependency not in raw:
                    self.issue(task_location, f"depends on unknown task {dependency!r}")
                    continue
                dependencies.update(expanded_names[dependency])
            if "dependencies" in task:
                depends = _success_condition(sorted(dependencies))

            items = fanout_items.get(name)
            expanded = (
                [(f"{name}[{index}]", item) for index, item in enumerate(items)]
                if items is not None
                else [(name, None)]
            )
            for expanded_name, item in expanded:
                nodes[expanded_name] = Node(
                    name=expanded_name,
                    template=template,
                    arguments=arguments,
                    artifact_arguments=artifact_arguments,
                    dependencies=frozenset(dependencies),
                    when=when,
                    depends=depends,
                    continue_on_failed=continue_on_failed,
                    continue_on_error=continue_on_error,
                    item=item,
                    **dynamic_fanouts.get(name, _fanout.NO_DYNAMIC_FIELDS),
                )
        return nodes

    def step_nodes(self, groups: Any, location: str, node_locations: dict[str, str]) -> dict[str, Node]:
        nodes: dict[str, Node] = {}
        previous: frozenset[str] = frozenset()
        seen_names: set[str] = set()
        for group_index, group in enumerate(groups):
            current: set[str] = set()
            for step_index, step in enumerate(group):
                name = step.get("name") if isinstance(step, Mapping) else None
                step_location = f"{location}[{group_index}][{name if isinstance(name, str) else step_index}]"
                step = self.keys(step, _STEP_KEYS, step_location)
                if not isinstance(name, str) or not _TASK_NAME.fullmatch(name):
                    self.issue(step_location, f"invalid step name {name!r}")
                    continue
                if name in seen_names:
                    self.issue(step_location, f"duplicate step name {name!r}")
                    continue
                seen_names.add(name)
                template = str(step.get("template"))
                arguments, artifact_arguments = self.arguments(
                    step.get("arguments", {}), f"{step_location}.arguments", "steps", template
                )
                self.check_artifact_fanout(step, step_location)
                continue_on_failed, continue_on_error = self.continue_on(
                    step.get("continueOn", {}), f"{step_location}.continueOn"
                )
                when = None
                if "when" in step:
                    when = _parse_when(
                        step["when"],
                        workflow_status_values=("Succeeded", "Failed", "Error")
                        if self.allow_workflow_status
                        else ("Running",),
                    )
                    if when is None:
                        self.issue(
                            f"{step_location}.when",
                            "only step outputs.result, declared workflow/input parameters, or item values"
                            " in a fan-out compared with a string literal using == or != are supported,"
                            " including whole expression tags for parameter comparisons",
                        )
                fanout = _fanout.normalize_fanout(step, prefix="steps", location=step_location, issue=self.issue)
                if fanout is None:
                    continue
                expanded = (
                    [(f"{name}[{index}]", item) for index, item in enumerate(fanout.items)]
                    if fanout.items is not None
                    else [(name, None)]
                )
                for expanded_name, item in expanded:
                    node_locations[expanded_name] = step_location
                    nodes[expanded_name] = Node(
                        name=expanded_name,
                        template=template,
                        arguments=arguments,
                        artifact_arguments=artifact_arguments,
                        dependencies=previous,
                        continue_on_failed=continue_on_failed,
                        continue_on_error=continue_on_error,
                        when=when,
                        item=item,
                        **(fanout.dynamic or _fanout.NO_DYNAMIC_FIELDS),
                    )
                    current.add(expanded_name)
            previous = frozenset(current) if current else previous

        return nodes

    def check_cycles(self, nodes: dict[str, Node], location: str) -> bool:
        state: dict[str, int] = {}
        found = False

        def visit(name: str, path: list[str]) -> None:
            nonlocal found
            if state.get(name) == 2:
                return
            if state.get(name) == 1:
                found = True
                cycle = " -> ".join([*path[path.index(name) :], name])
                self.issue(location, f"dependency cycle: {cycle}")
                return
            state[name] = 1
            for dependency in sorted(nodes[name].dependencies):
                visit(dependency, [*path, name])
            state[name] = 2

        for name in nodes:
            visit(name, [])
        return found

    def check_binding(self, template: str, inputs: tuple[InputParameter, ...], node: Node, location: str) -> None:
        declared = {p.name for p in inputs}
        for name in node.arguments:
            if name not in declared:
                self.issue(f"{location}.arguments.parameters[{name}]", f"template {template!r} has no input {name!r}")
        for parameter in inputs:
            if parameter.default is None and parameter.name not in node.arguments:
                self.issue(location, f"missing argument for required input {parameter.name!r}")

    def check_artifact_bindings(
        self,
        executable: ScriptTemplate | ContainerTemplate,
        node: Node,
        nodes: dict[str, Node],
        ancestors: set[str],
        location: str,
        prefix: Literal["tasks", "steps"],
    ) -> None:
        arguments_location = f"{location}.arguments.artifacts"
        declared = {item.name for item in executable.input_artifacts}
        for item in executable.input_artifacts:
            if item.name not in node.artifact_arguments:
                self.issue(f"{arguments_location}[{item.name}]", f"missing binding for input artifact {item.name!r}")
        for name, reference in node.artifact_arguments.items():
            binding_location = f"{arguments_location}[{name}]"
            if name not in declared:
                self.issue(binding_location, f"template {executable.name!r} has no input artifact {name!r}")
            if reference.task not in ancestors:
                message = (
                    "artifact source must be an ancestor DAG task"
                    if prefix == "tasks"
                    else "artifact source must be a step in an earlier group"
                )
                self.issue(f"{binding_location}.from", message)
                continue
            producer = nodes[reference.task]
            producer_executable = (
                self.executable(producer.template)
                if self.template_kind(producer.template) in _EXECUTABLE_KINDS
                else None
            )
            if producer_executable is None or not any(
                item.name == reference.artifact for item in producer_executable.output_artifacts
            ):
                self.issue(
                    f"{binding_location}.from",
                    f"{reference.task!r} has no declared output artifact {reference.artifact!r}",
                )

    def check_references(
        self,
        text: str,
        location: str,
        *,
        inputs: set[str],
        prefix: str | None,
        results: set[str],
        graph_nodes: set[str],
        item: _fanout.ItemScalar | dict[str, _fanout.ItemScalar] | None = None,
        allow_dynamic_item: bool = False,
        parameter_sources: dict[str, Node | None] | None = None,
        simple_parameters_only: bool = False,
    ) -> None:
        for reference in templating.references(text):
            if simple_parameters_only and not reference.startswith(("inputs.parameters.", "workflow.parameters.")):
                self.issue(location, "container args support only simple input and workflow parameter references")
                continue
            if reference.startswith("="):
                variable = templating.expression_reference(reference)
                if variable is None or not (location.endswith(".source") or "arguments.parameters[" in location):
                    self.issue(
                        location,
                        "only direct variable references and string parameter comparisons are supported "
                        "in inline Script sources and graph task arguments",
                    )
                    continue
                reference = variable
            if (item is not None or allow_dynamic_item) and reference == "item":
                continue
            if reference.startswith("item."):
                if allow_dynamic_item:
                    continue
                if isinstance(item, dict):
                    field = reference[len("item.") :]
                    if field in item:
                        continue
                    self.issue(location, f"{{{{{reference}}}}} refers to an undeclared item field")
                else:
                    self.issue(location, f"{{{{{reference}}}}} requires an object fan-out item")
                continue
            if reference == "workflow.status":
                graph_argument = "arguments.parameters[" in location
                if not location.endswith(".source") and (
                    prefix not in {"steps", "tasks"}
                    or (not location.endswith(".when") and not graph_argument and not self.allow_workflow_status)
                ):
                    self.issue(
                        location,
                        "{{workflow.status}} is supported in inline Script sources, DAG/Steps when conditions, "
                        "and graph task arguments",
                    )
                continue
            kind = templating.classify(reference)
            if kind is None:
                self.issue(location, f"unsupported variable {{{{{reference}}}}}")
            elif kind[0] == "input" and kind[1] not in inputs:
                self.issue(location, f"{{{{{reference}}}}} refers to an undeclared input")
            elif kind[0] == "workflow" and kind[1] not in self.globals:
                self.issue(location, f"{{{{{reference}}}}} refers to an undeclared workflow parameter")
            elif len(kind) == 3:
                if kind[0] != prefix:
                    self.issue(location, f"{{{{{reference}}}}} is not available here")
                elif kind[2] == "status":
                    graph_argument = "arguments.parameters[" in location
                    if not location.endswith(".when") and not graph_argument:
                        self.issue(
                            location,
                            "task and step status references are supported only in when conditions "
                            "and graph task arguments",
                        )
                    elif kind[1] not in results:
                        self.issue(
                            location,
                            f"{{{{{reference}}}}} refers to a {'task' if prefix == 'tasks' else 'step'}"
                            " that has not run before this one",
                        )
                elif kind[1] in graph_nodes:
                    self.issue(
                        location,
                        f"{{{{{reference}}}}} refers to a DAG or Steps template, which has no outputs.result",
                    )
                elif kind[1] not in results:
                    self.issue(
                        location,
                        f"{{{{{reference}}}}} refers to a {'task' if prefix == 'tasks' else 'step'}"
                        " that has not run before this one",
                    )
            elif len(kind) == 4:
                if parameter_sources is None or kind[0] != prefix:
                    self.issue(location, f"{{{{{reference}}}}} is not available here")
                else:
                    self.check_output_parameter_reference(
                        kind[1], kind[3], parameter_sources, results, location, prefix
                    )

    def check_output_parameter_reference(
        self,
        source: str,
        name: str,
        sources: dict[str, Node | None],
        results: set[str] | None,
        location: str,
        prefix: str,
    ) -> None:
        producer_node = sources.get(source)
        if source in sources and producer_node is None:
            self.issue(location, f"named output parameters from fan-out source {source!r} are not supported")
        elif results is None and producer_node is None:
            kind = "task" if prefix == "tasks" else "step"
            self.issue(location, f"output parameter source {source!r} must be a {kind} in this template")
        elif producer_node is None or (results is not None and source not in results):
            message = (
                "output parameter source must be an ancestor DAG task"
                if prefix == "tasks"
                else "output parameter source must be a step in an earlier group"
            )
            self.issue(location, message)
        else:
            graph = self.graphs.get(producer_node.template)
            if graph is not None:
                declared = name in graph.output_parameters
            else:
                producer = (
                    self.executable(producer_node.template)
                    if self.template_kind(producer_node.template) in _EXECUTABLE_KINDS
                    else None
                )
                declared = producer is not None and any(
                    parameter.name == name for parameter in producer.output_parameters
                )
            if not declared:
                self.issue(location, f"{source!r} has no declared output parameter {name!r}")


def _parse_depends(expression: Any) -> tuple[DependsToken, ...] | None:
    if not isinstance(expression, str):
        return None
    tokens = _DEPENDS_TOKEN.findall(expression)
    if not tokens or "".join(tokens) != re.sub(r"\s+", "", expression) or len(tokens) > 128:
        return None

    index = 0

    def primary() -> list[DependsToken] | None:
        nonlocal index
        if index == len(tokens):
            return None
        negated = tokens[index] == "!"
        if negated:
            index += 1
            if index == len(tokens) or tokens[index] == "(":
                return None
        if tokens[index] == "(":
            index += 1
            result = disjunction()
            if result is None or index == len(tokens) or tokens[index] != ")":
                return None
            index += 1
            return result
        token = tokens[index]
        if token in ("&&", "||", ")", "!"):
            return None
        index += 1
        task, separator, phase = token.partition(".")
        if not _TASK_NAME.fullmatch(task):
            return None
        status: _DependsPhase = cast(_DependsPhase, phase) if separator else "Succeeded"
        result = [DependsToken(kind="status", task=task, phase=status)]
        if negated:
            result.append(DependsToken(kind="not"))
        return result

    def conjunction() -> list[DependsToken] | None:
        nonlocal index
        result = primary()
        if result is None:
            return None
        while index < len(tokens) and tokens[index] == "&&":
            index += 1
            right = primary()
            if right is None:
                return None
            result.extend(right)
            result.append(DependsToken(kind="and"))
        return result

    def disjunction() -> list[DependsToken] | None:
        nonlocal index
        result = conjunction()
        if result is None:
            return None
        while index < len(tokens) and tokens[index] == "||":
            index += 1
            right = conjunction()
            if right is None:
                return None
            result.extend(right)
            result.append(DependsToken(kind="or"))
        return result

    parsed = disjunction()
    if parsed is None or index != len(tokens):
        return None
    return tuple(parsed)


def _success_condition(dependencies: Any) -> tuple[DependsToken, ...]:
    tokens = []
    for index, dependency in enumerate(dependencies):
        tokens.append(DependsToken(kind="status", task=dependency, phase="Succeeded"))
        if index:
            tokens.append(DependsToken(kind="and"))
    return tuple(tokens)


def _parse_when(expression: Any, *, workflow_status_values: tuple[str, ...] = ()) -> WhenCondition | None:
    if not isinstance(expression, str):
        return None
    if comparison := templating.parameter_comparison(expression):
        reference, operator, value = comparison
        return WhenCondition(reference=reference, operator="==" if operator == "==" else "!=", value=value)
    match = _WHEN.fullmatch(expression)
    if match is None:
        return None
    value = next(group for group in match.groups()[2:] if group is not None)
    reference = match.group(1)
    if reference == "workflow.status" and value not in workflow_status_values:
        return None
    operator = cast(Literal["==", "!="], match.group(2))
    return WhenCondition(reference=reference, operator=operator, value=value)


def _ancestors(nodes: dict[str, Node]) -> dict[str, set[str]]:
    cache: dict[str, set[str]] = {}

    def collect(name: str) -> set[str]:
        if name not in cache:
            found: set[str] = set()
            for dependency in nodes[name].dependencies:
                found.add(dependency)
                found |= collect(dependency)
            cache[name] = found
        return cache[name]

    return {name: collect(name) for name in nodes}
