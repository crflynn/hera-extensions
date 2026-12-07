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
from collections.abc import Mapping
from typing import Any
from typing import Literal
from typing import cast

from pydantic import BaseModel
from pydantic import ConfigDict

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
_SCRIPT_KEYS = {"image", "command", "source", "args"}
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
_ARGUMENT_PARAMETER_KEYS = {"name", "value", "description"}
_TASK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
_WHEN = re.compile(
    r"""\s*\{\{\s*((?:item(?:\.[A-Za-z_][A-Za-z0-9_.-]*)?|tasks\.[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:outputs\.result|status)|steps\.[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:outputs\.result|status)|workflow\.status|workflow\.parameters\.[A-Za-z0-9_][A-Za-z0-9_.-]*|inputs\.parameters\.[A-Za-z0-9_][A-Za-z0-9_.-]*))\s*\}\}\s*(==|!=)\s*(?:'([^']*)'|"([^"]*)"|([A-Za-z0-9_.:/-]+))\s*\Z"""
)
_TASK_RESULT_REFERENCE = re.compile(r"\s*\{\{\s*tasks\.([A-Za-z0-9][A-Za-z0-9_-]*)\.outputs\.result\s*\}\}\s*\Z")
_STEP_RESULT_REFERENCE = re.compile(r"\s*\{\{\s*steps\.([A-Za-z0-9][A-Za-z0-9_-]*)\.outputs\.result\s*\}\}\s*\Z")
_DYNAMIC_SEQUENCE_REFERENCE = re.compile(r"\s*\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}\s*\Z")
_INPUT_PARAMETER_REFERENCE = re.compile(r"\s*\{\{\s*inputs\.parameters\.([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*\}\}\s*\Z")
_DEPENDS_TOKEN = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9_-]*(?:\.(?:AnySucceeded|AllFailed|Succeeded|Failed|Skipped|Omitted|Errored))?|&&|\|\||[()!]"
)
_ItemScalar = str | int | bool | float
_DependsPhase = Literal["Succeeded", "Failed", "Skipped", "Omitted", "Errored", "AnySucceeded", "AllFailed"]
_RetryPolicy = Literal["Always", "OnError", "OnFailure"]
_MAX_SEQUENCE_ITEMS = 10_000
_MAX_SEQUENCE_INTEGER = 2**63 - 1
_SEQUENCE_INTEGER = re.compile(r"[0-9]+\Z")
_MAX_SEQUENCE_FORMAT_WIDTH = 64
_SEQUENCE_FORMAT = re.compile(r"([^%]*)%(0?)([1-9][0-9]*)?([dX])([^%]*)\Z")


def _is_supported_item_scalar(value: Any) -> bool:
    return isinstance(value, str) or type(value) in (int, bool) or (type(value) is float and math.isfinite(value))


def _is_supported_item(value: Any) -> bool:
    return _is_supported_item_scalar(value) or (
        isinstance(value, Mapping)
        and all(isinstance(key, str) and _is_supported_item_scalar(item) for key, item in value.items())
    )


def _is_supported_item_list(value: Any) -> bool:
    return isinstance(value, list) and all(_is_supported_item(item) for item in value)


def _sequence_integer(value: Any) -> int | None:
    if type(value) is int:
        return value if 0 <= value <= _MAX_SEQUENCE_INTEGER else None
    if not isinstance(value, str) or not _SEQUENCE_INTEGER.fullmatch(value):
        return None
    try:
        parsed = int(value)
    except ValueError:
        return None
    return parsed if parsed <= _MAX_SEQUENCE_INTEGER else None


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
    if _SEQUENCE_INTEGER.fullmatch(value):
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
    if not isinstance(value, str) or not value or _SEQUENCE_INTEGER.fullmatch(value):
        return None
    seconds = _retry_duration_seconds(value)
    return seconds if seconds is not None and seconds > 0 else None


class _SequenceError(ValueError):
    def __init__(self, message: str, *, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


def _sequence_items(sequence: Mapping[str, Any], *, dynamic: bool = False) -> list[int | str]:
    format_match = None
    format_spec = None
    if "format" in sequence:
        format_value = sequence["format"]
        format_match = _SEQUENCE_FORMAT.fullmatch(format_value) if isinstance(format_value, str) else None
        if format_match is None:
            raise _SequenceError(
                "only one integer %d or %X directive with literal text is supported",
                field="format",
            )
        zero_pad, width, kind = format_match.group(2, 3, 4)
        if (zero_pad and width is None) or (
            width is not None and (len(width) > 2 or int(width) > _MAX_SEQUENCE_FORMAT_WIDTH)
        ):
            raise _SequenceError(f"format width must be between 1 and {_MAX_SEQUENCE_FORMAT_WIDTH}", field="format")
        format_spec = f"{zero_pad}{width or ''}{kind}"

    has_count = "count" in sequence
    has_end = "end" in sequence
    if has_count == has_end:
        raise _SequenceError("specify exactly one of count or end")

    start = _sequence_integer(sequence.get("start", "0"))
    limit_name = "count" if has_count else "end"
    limit = _sequence_integer(sequence.get(limit_name))
    if start is None or limit is None:
        raise _SequenceError("start and count/end must be non-negative 64-bit integers")

    if has_count:
        count = limit
    else:
        if limit < start:
            raise _SequenceError("end must be greater than or equal to start")
        count = limit - start + 1

    if count > _MAX_SEQUENCE_ITEMS:
        kind = "dynamic" if dynamic else "static"
        raise _SequenceError(f"{kind} withSequence cannot expand more than {_MAX_SEQUENCE_ITEMS:,} items")
    if count and start + count - 1 > _MAX_SEQUENCE_INTEGER:
        raise _SequenceError("sequence values must fit in a non-negative 64-bit integer")
    if format_match is None:
        return list(range(start, start + count))
    prefix, _, _, _, suffix = format_match.groups()
    return [f"{prefix}{value:{format_spec}}{suffix}" for value in range(start, start + count)]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class InputParameter(_Frozen):
    name: str
    default: str | None


class RetryBackoff(_Frozen):
    duration_seconds: float
    factor: int
    cap_seconds: float | None
    max_duration_seconds: float | None


class ScriptTemplate(_Frozen):
    name: str
    image: str | None
    source: str
    inputs: tuple[InputParameter, ...]
    active_deadline_seconds: int | None = None
    timeout_seconds: float | None = None
    pending_timeout_seconds: float | None = None
    retry_backoff: RetryBackoff | None = None
    retry_limit: int = 0
    retry_policy: _RetryPolicy = "OnFailure"
    entrypoint: str | None = None
    """`<module>:<function>` for a Hera runner-constructor script; `None` for an inline script."""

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
    """One schedulable unit: a DAG task, a step, or a script entrypoint."""

    name: str
    template: str
    arguments: dict[str, str]
    dependencies: frozenset[str]
    continue_on_failed: bool = False
    continue_on_error: bool = False
    depends: tuple[DependsToken, ...] | None = None
    when: WhenCondition | None = None
    item: _ItemScalar | dict[str, _ItemScalar] | None = None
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


class GraphTemplate(_Frozen):
    """A DAG or Steps template, or the one-node graph that runs a script entrypoint.

    Node names are local to the template, as Argo scopes `{{tasks.<name>}}` and `{{steps.<name>}}`.
    """

    name: str
    kind: Literal["dag", "steps", "script"]
    reference_prefix: Literal["tasks", "steps"]
    fail_fast: bool
    inputs: tuple[InputParameter, ...]
    nodes: dict[str, Node]


class Plan(_Frozen):
    entrypoint: str
    workflow_parameters: dict[str, str | None]
    root: GraphTemplate
    graphs: dict[str, GraphTemplate]
    """Every DAG and Steps template that the entrypoint calls, directly or through other templates."""
    scripts: dict[str, ScriptTemplate]
    active_deadline_seconds: int | None = None
    on_exit: GraphTemplate | None = None

    def is_graph(self, node: Node) -> bool:
        """Whether `node` calls a DAG or Steps template rather than a script."""
        return node.template in self.graphs


def _script_graph(name: str, script: ScriptTemplate) -> GraphTemplate:
    node = Node(
        name=name,
        template=name,
        arguments={parameter.name: f"{{{{inputs.parameters.{parameter.name}}}}}" for parameter in script.inputs},
        dependencies=frozenset(),
    )
    return GraphTemplate(
        name=name,
        kind="script",
        reference_prefix="tasks",
        fail_fast=True,
        inputs=script.inputs,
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


def build_plan(manifest: Mapping[str, Any]) -> tuple[Plan | None, list[Issue]]:
    """Check `manifest` and return an execution plan, or `None` and the issues that block it."""
    checker = _Checker()
    plan = checker.check(manifest)
    return (plan if not checker.issues else None), checker.issues


def _as_string(value: Any) -> str:
    return templating.parameter_value(value)


class _Checker:
    def __init__(self) -> None:
        self.issues: list[Issue] = []
        self.templates: dict[str, dict[str, Any]] = {}
        self.globals: set[str] = set()
        self.kinds: dict[str, Literal["dag", "steps", "script"] | None] = {}
        self.scripts: dict[str, ScriptTemplate | None] = {}
        self.graphs: dict[str, GraphTemplate] = {}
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

    def sequence_items(self, value: Any, location: str) -> list[int | str] | None:
        sequence = self.keys(value, {"count", "end", "format", "start"}, location)
        try:
            return _sequence_items(sequence)
        except _SequenceError as error:
            error_location = f"{location}.{error.field}" if error.field is not None else location
            self.issue(error_location, str(error))
            return None

    def literal_items(self, value: Any, location: str) -> list[Any] | None:
        try:
            items = json.loads(value) if isinstance(value, str) else None
        except (ValueError, RecursionError):
            items = None
        if not _is_supported_item_list(items):
            self.issue(
                location,
                "only literal JSON arrays of supported scalar values or objects with "
                "supported scalar fields are supported",
            )
            return None
        return items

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
        if kind == "script":
            script = self.script(entrypoint)
            if script is None:
                return None
            root = _script_graph(entrypoint, script)
        else:
            root = self.graph(entrypoint, [])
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
                    if on_exit_kind == "script":
                        on_exit_script = self.script(on_exit_name)
                        if on_exit_script is not None:
                            on_exit = _script_graph(on_exit_name, on_exit_script)
                    elif on_exit_kind is not None:
                        on_exit = self.graph(on_exit_name, [])
                finally:
                    self.allow_workflow_status = False
        return Plan(
            entrypoint=entrypoint,
            workflow_parameters=workflow_parameters,
            root=root,
            graphs=dict(self.graphs),
            scripts={name: script for name, script in self.scripts.items() if script is not None},
            active_deadline_seconds=active_deadline_seconds,
            on_exit=on_exit,
        )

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
                "activeDeadlineSeconds is supported only on script templates",
            )
        if "timeout" in template:
            self.issue(f"{location}.timeout", "timeout is supported only on script templates")
        if "pendingTimeout" in template:
            self.issue(
                f"{location}.pendingTimeout",
                "pendingTimeout is supported only on script templates",
            )
        inputs = self.inputs(template, location)
        stack = [*stack, name]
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
            nodes = self.step_nodes(template["steps"], f"{location}.steps")
            prefix = "steps"

        has_cycle = self.check_cycles(nodes, location)
        ancestors = {node: set(nodes) for node in nodes} if has_cycle else _ancestors(nodes)
        graph_nodes = {node.name for node in nodes.values() if self.template_kind(node.template) in ("dag", "steps")}
        input_names = {p.name for p in inputs}
        for node in nodes.values():
            node_location = f"{location}.{'dag.tasks' if kind == 'dag' else 'steps'}[{node.name}]"
            if node.template not in self.templates:
                self.issue(f"{node_location}.template", f"template {node.template!r} does not exist")
                continue
            callee_kind = self.template_kind(node.template)
            if node.item is not None and callee_kind != "script":
                self.issue(node_location, "fan-out is supported only for script templates")
            callee_inputs: tuple[InputParameter, ...] | None = None
            if callee_kind == "script":
                script = self.script(node.template)
                callee_inputs = None if script is None else script.inputs
            elif callee_kind is not None and node.template in stack:
                cycle = " -> ".join([*stack[stack.index(node.template) :], node.template])
                self.issue(
                    f"{node_location}.template",
                    f"template recursion: {cycle}; recursive templates are not supported",
                )
                continue
            elif callee_kind is not None:
                callee_inputs = self.graph(node.template, stack).inputs
            if callee_inputs is None:
                continue
            self.check_binding(node.template, callee_inputs, node, node_location)
            for argument, value in node.arguments.items():
                self.check_references(
                    value,
                    f"{node_location}.arguments.parameters[{argument}]",
                    inputs=input_names,
                    prefix=prefix,
                    results=ancestors[node.name],
                    graph_nodes=graph_nodes,
                    item=node.item,
                    allow_dynamic_item=(
                        node.with_param_from is not None
                        or node.with_param_input is not None
                        or node.with_param_parameter is not None
                        or node.with_sequence_sources is not None
                        or node.with_sequence_parameters is not None
                        or node.with_sequence_inputs is not None
                        or node.with_sequence_format_parameter is not None
                        or node.with_sequence_format_source is not None
                        or node.with_sequence_format_input is not None
                    ),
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
                if callee_kind != "script":
                    self.issue(f"{node_location}.when", "when conditions are supported only on script tasks")
                self.check_references(
                    "{{" + node.when.reference + "}}",
                    f"{node_location}.when",
                    inputs=input_names,
                    prefix=prefix,
                    results=ancestors[node.name],
                    graph_nodes=graph_nodes,
                    item=node.item,
                    allow_dynamic_item=(
                        node.with_param_from is not None
                        or node.with_param_input is not None
                        or node.with_param_parameter is not None
                        or node.with_sequence_sources is not None
                        or node.with_sequence_parameters is not None
                        or node.with_sequence_inputs is not None
                        or node.with_sequence_format_parameter is not None
                        or node.with_sequence_format_source is not None
                        or node.with_sequence_format_input is not None
                    ),
                )

        graph = GraphTemplate(
            name=name,
            kind=cast(Literal["dag", "steps"], kind),
            reference_prefix=prefix,
            fail_fast=fail_fast,
            inputs=inputs,
            nodes=nodes,
        )
        self.graphs[name] = graph
        return graph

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

    def template_kind(self, name: str) -> Literal["dag", "steps", "script"] | None:
        """Return the type of template `name`, reporting its issues the first time; `None` if it cannot run."""
        if name in self.kinds:
            return self.kinds[name]
        template = self.templates.get(name)
        if template is None:
            return None
        location = f"spec.templates[{name}]"
        types = [key for key in template if key in _TEMPLATE_TYPES]
        kind: Literal["dag", "steps", "script"] | None = None
        if len(types) != 1:
            self.issue(location, f"expected exactly one template type, found {types or 'none'}")
        elif types[0] not in _SUPPORTED_TYPES:
            self.issue(f"{location}.{types[0]}", f"{types[0]} templates are not supported by the local runner")
        else:
            kind = cast(Literal["dag", "steps", "script"], types[0])
            allowed = _TEMPLATE_KEYS | {kind} | ({"failFast"} if kind == "dag" else set())
            if kind == "script":
                allowed.add("retryStrategy")
            self.keys(template, allowed, location)
        self.kinds[name] = kind
        return kind

    def inputs(self, template: dict[str, Any], location: str) -> tuple[InputParameter, ...]:
        inputs = self.keys(template.get("inputs", {}), _INPUTS_KEYS, f"{location}.inputs")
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

    def script(self, name: str) -> ScriptTemplate | None:
        """Check the script template `name` once and return it, or `None` if it cannot run."""
        if name not in self.scripts:
            self.scripts[name] = self.check_script(name)
        return self.scripts[name]

    def check_script(self, name: str) -> ScriptTemplate | None:
        template = self.templates[name]
        location = f"spec.templates[{name}]"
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
        script = self.keys(template["script"], _SCRIPT_KEYS, f"{location}.script")
        inputs = self.inputs(template, location)
        command = script.get("command", ["python"])
        if command not in _PYTHON_COMMANDS:
            self.issue(f"{location}.script.command", f"only Python scripts can run locally, got command {command!r}")
        source = script.get("source")
        if not isinstance(source, str):
            self.issue(f"{location}.script.source", "script has no source")
            return None
        if "args" in script:
            return self.runner_script(
                name,
                script,
                source,
                inputs,
                active_deadline_seconds,
                timeout_seconds,
                retry_limit,
                retry_backoff,
                retry_policy,
                pending_timeout_seconds,
            )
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
        return ScriptTemplate(
            name=name,
            image=script.get("image"),
            source=source,
            inputs=inputs,
            active_deadline_seconds=active_deadline_seconds,
            timeout_seconds=timeout_seconds,
            pending_timeout_seconds=pending_timeout_seconds,
            retry_limit=retry_limit,
            retry_backoff=retry_backoff,
            retry_policy=retry_policy,
        )

    def runner_script(
        self,
        name: str,
        script: dict[str, Any],
        source: str,
        inputs: tuple[InputParameter, ...],
        active_deadline_seconds: int | None,
        timeout_seconds: float | None,
        retry_limit: int,
        retry_backoff: RetryBackoff | None,
        retry_policy: _RetryPolicy,
        pending_timeout_seconds: float | None,
    ) -> ScriptTemplate | None:
        """Check a script made by Hera's runner constructor, the only form with `args` that can run locally."""
        location = f"spec.templates[{name}].script"
        entrypoint = constructors.runner_entrypoint(script["args"])
        if entrypoint is None:
            self.issue(
                f"{location}.args",
                "only the args that Hera's runner constructor writes"
                f" (-m {constructors.RUNNER_MODULE} -e <module>:<function>) are supported",
            )
            return None
        if source.strip() != constructors.RUNNER_SOURCE:
            self.issue(f"{location}.source", f"a Hera runner script must have source {constructors.RUNNER_SOURCE!r}")
            return None
        return ScriptTemplate(
            name=name,
            image=script.get("image"),
            source=source,
            inputs=inputs,
            entrypoint=entrypoint,
            active_deadline_seconds=active_deadline_seconds,
            timeout_seconds=timeout_seconds,
            pending_timeout_seconds=pending_timeout_seconds,
            retry_limit=retry_limit,
            retry_backoff=retry_backoff,
            retry_policy=retry_policy,
        )

    def arguments(self, value: Any, location: str) -> dict[str, str]:
        arguments = self.keys(value, _ARGUMENTS_KEYS, location)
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
        return result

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
        dynamic_fanout_sources: dict[str, str] = {}
        dynamic_fanout_inputs: dict[str, str] = {}
        dynamic_fanout_parameters: dict[str, str] = {}
        dynamic_sequence_specs: dict[str, dict[str, Any]] = {}
        dynamic_sequence_sources: dict[str, dict[Literal["count", "start", "end"], str]] = {}
        dynamic_sequence_parameters: dict[str, dict[Literal["count", "start", "end"], str]] = {}
        dynamic_sequence_inputs: dict[str, dict[Literal["count", "start", "end"], str]] = {}
        dynamic_sequence_format_parameters: dict[str, str] = {}
        dynamic_sequence_format_sources: dict[str, str] = {}
        dynamic_sequence_format_inputs: dict[str, str] = {}
        for name, task in raw.items():
            task_location = f"{location}.tasks[{name}]"
            fanout_fields = ("withItems", "withParam", "withSequence")
            if sum(field in task for field in fanout_fields) > 1:
                self.issue(task_location, "withItems, withParam, and withSequence cannot be used together")
                continue
            if "withItems" in task:
                fanout_field = "withItems"
                items = task[fanout_field]
                if not _is_supported_item_list(items):
                    self.issue(
                        f"{task_location}.withItems",
                        "only static lists of supported scalar values or objects with "
                        "supported scalar fields are supported",
                    )
                    continue
            elif "withParam" in task:
                fanout_field = "withParam"
                dynamic_source = _task_result_source(task[fanout_field])
                dynamic_input = _dynamic_input_source(task[fanout_field])
                dynamic_parameter = _dynamic_workflow_parameter_source(task[fanout_field])
                if dynamic_source is not None:
                    dynamic_fanout_sources[name] = dynamic_source
                    continue
                if dynamic_input is not None:
                    dynamic_fanout_inputs[name] = dynamic_input
                    continue
                if dynamic_parameter is not None:
                    dynamic_fanout_parameters[name] = dynamic_parameter
                    continue
                items = self.literal_items(task[fanout_field], f"{task_location}.withParam")
                if items is None:
                    continue
            elif "withSequence" in task:
                fanout_field = "withSequence"
                sequence = task[fanout_field]
                dynamic_sources = _dynamic_sequence_sources(sequence)
                dynamic_parameters = _dynamic_sequence_parameters(sequence)
                dynamic_inputs = _dynamic_sequence_inputs(sequence)
                dynamic_format_parameter = _dynamic_workflow_parameter_source(sequence.get("format"))
                dynamic_format_source = _task_result_source(sequence.get("format"))
                dynamic_format_input = _dynamic_input_source(sequence.get("format"))
                dynamic_fields = set(dynamic_sources or ()) | set(dynamic_parameters or ()) | set(dynamic_inputs or ())
                if (
                    dynamic_fields
                    or dynamic_format_source is not None
                    or dynamic_format_parameter is not None
                    or dynamic_format_input is not None
                ):
                    if len(dynamic_fields) > 2:
                        self.issue(
                            f"{task_location}.withSequence",
                            "at most two dynamic sequence bounds are supported",
                        )
                        continue
                    static_sequence = dict(sequence)
                    if (
                        dynamic_format_parameter is not None
                        or dynamic_format_source is not None
                        or dynamic_format_input is not None
                    ):
                        static_sequence["format"] = "%d"
                    if {"start", "end"} <= dynamic_fields:
                        static_sequence["start"] = "0"
                        static_sequence["end"] = "0"
                    if "count" in dynamic_fields:
                        static_sequence["count"] = "1"
                    if "start" in dynamic_fields and "end" not in dynamic_fields:
                        static_sequence["start"] = static_sequence.get("end", "0")
                    if "end" in dynamic_fields and "start" not in dynamic_fields:
                        static_sequence["end"] = static_sequence.get("start", "0")
                    if self.sequence_items(static_sequence, f"{task_location}.withSequence") is None:
                        continue
                    dynamic_sequence_specs[name] = dict(sequence)
                    if dynamic_sources is not None:
                        dynamic_sequence_sources[name] = dynamic_sources
                    if dynamic_parameters is not None:
                        dynamic_sequence_parameters[name] = dynamic_parameters
                    if dynamic_inputs is not None:
                        dynamic_sequence_inputs[name] = dynamic_inputs
                    if dynamic_format_parameter is not None:
                        dynamic_sequence_format_parameters[name] = dynamic_format_parameter
                    if dynamic_format_source is not None:
                        dynamic_sequence_format_sources[name] = dynamic_format_source
                    if dynamic_format_input is not None:
                        dynamic_sequence_format_inputs[name] = dynamic_format_input
                    continue
                items = self.sequence_items(sequence, f"{task_location}.withSequence")
                if items is None:
                    continue
            else:
                continue
            if not items:
                self.issue(f"{task_location}.{fanout_field}", "DAG fan-out lists must not be empty")
                continue
            fanout_items[name] = items
            expanded_names[name] = [f"{name}[{index}]" for index in range(len(items))]

        fanout_names = set(fanout_items)
        dynamic_fanout_names = (
            set(dynamic_fanout_sources)
            | set(dynamic_fanout_inputs)
            | set(dynamic_fanout_parameters)
            | set(dynamic_sequence_sources)
            | set(dynamic_sequence_parameters)
            | set(dynamic_sequence_inputs)
            | set(dynamic_sequence_format_parameters)
            | set(dynamic_sequence_format_sources)
            | set(dynamic_sequence_format_inputs)
        )
        for name, task in raw.items():
            task_location = f"{location}.tasks[{name}]"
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
                    template=str(task.get("template")),
                    arguments=self.arguments(task.get("arguments", {}), f"{task_location}.arguments"),
                    dependencies=frozenset(dependencies),
                    when=when,
                    depends=depends,
                    continue_on_failed=continue_on_failed,
                    continue_on_error=continue_on_error,
                    item=item,
                    with_param_from=dynamic_fanout_sources.get(name),
                    with_param_input=dynamic_fanout_inputs.get(name),
                    with_param_parameter=dynamic_fanout_parameters.get(name),
                    with_sequence_spec=dynamic_sequence_specs.get(name),
                    with_sequence_sources=dynamic_sequence_sources.get(name),
                    with_sequence_parameters=dynamic_sequence_parameters.get(name),
                    with_sequence_inputs=dynamic_sequence_inputs.get(name),
                    with_sequence_format_parameter=dynamic_sequence_format_parameters.get(name),
                    with_sequence_format_source=dynamic_sequence_format_sources.get(name),
                    with_sequence_format_input=dynamic_sequence_format_inputs.get(name),
                )
        return nodes

    def step_nodes(self, groups: Any, location: str) -> dict[str, Node]:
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
                arguments = self.arguments(step.get("arguments", {}), f"{step_location}.arguments")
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
                fanout_fields = ("withItems", "withParam", "withSequence")
                if sum(field in step for field in fanout_fields) > 1:
                    self.issue(step_location, "withItems, withParam, and withSequence cannot be used together")
                    continue
                with_sequence_spec: dict[str, Any] | None = None
                with_sequence_sources: dict[Literal["count", "start", "end"], str] | None = None
                with_sequence_parameters: dict[Literal["count", "start", "end"], str] | None = None
                with_sequence_inputs: dict[Literal["count", "start", "end"], str] | None = None
                with_sequence_format_parameter: str | None = None
                with_sequence_format_source: str | None = None
                with_sequence_format_input: str | None = None
                with_param_from = None
                with_param_input = None
                with_param_parameter = None
                if "withItems" in step:
                    items = step["withItems"]
                    supported_items = _is_supported_item_list(items)
                    if not supported_items:
                        self.issue(
                            f"{step_location}.withItems",
                            "only static lists of supported scalar values or objects with "
                            "supported scalar fields are supported",
                        )
                        continue
                    expanded = [(f"{name}[{index}]", item) for index, item in enumerate(items)]
                elif "withSequence" in step:
                    sequence = step["withSequence"]
                    dynamic_sources = _dynamic_sequence_sources(sequence, prefix="steps")
                    dynamic_parameters = _dynamic_sequence_parameters(sequence)
                    dynamic_inputs = _dynamic_sequence_inputs(sequence)
                    dynamic_format_parameter = _dynamic_workflow_parameter_source(sequence.get("format"))
                    dynamic_format_source = _step_result_source(sequence.get("format"))
                    dynamic_format_input = _dynamic_input_source(sequence.get("format"))
                    dynamic_fields = (
                        set(dynamic_sources or ()) | set(dynamic_parameters or ()) | set(dynamic_inputs or ())
                    )
                    if len(dynamic_fields) > 2:
                        self.issue(
                            f"{step_location}.withSequence",
                            "at most two dynamic sequence bounds are supported",
                        )
                        continue
                    if (
                        dynamic_fields
                        or dynamic_format_source is not None
                        or dynamic_format_parameter is not None
                        or dynamic_format_input is not None
                    ):
                        if dynamic_sources is not None:
                            with_sequence_sources = dynamic_sources
                        if dynamic_parameters is not None:
                            with_sequence_parameters = dynamic_parameters
                        if dynamic_inputs is not None:
                            with_sequence_inputs = dynamic_inputs
                        if dynamic_format_parameter is not None:
                            with_sequence_format_parameter = dynamic_format_parameter
                        if dynamic_format_source is not None:
                            with_sequence_format_source = dynamic_format_source
                        if dynamic_format_input is not None:
                            with_sequence_format_input = dynamic_format_input
                        with_sequence_spec = dict(sequence)
                        static_sequence = dict(sequence)
                        if (
                            dynamic_format_source is not None
                            or dynamic_format_parameter is not None
                            or dynamic_format_input is not None
                        ):
                            static_sequence["format"] = "%d"
                        for field in dynamic_fields:
                            if field == "count":
                                static_sequence["count"] = "1"
                            elif field == "start":
                                static_sequence["start"] = (
                                    "0" if "end" in dynamic_fields else static_sequence.get("end", "0")
                                )
                            else:
                                static_sequence["end"] = (
                                    "0" if "start" in dynamic_fields else static_sequence.get("start", "0")
                                )
                        if self.sequence_items(static_sequence, f"{step_location}.withSequence") is None:
                            continue
                        expanded = [(name, None)]
                    else:
                        items = self.sequence_items(sequence, f"{step_location}.withSequence")
                        if items is None:
                            continue
                        expanded = [(f"{name}[{index}]", item) for index, item in enumerate(items)]
                elif "withParam" in step:
                    dynamic_source = _step_result_source(step["withParam"])
                    dynamic_input = _dynamic_input_source(step["withParam"])
                    dynamic_parameter = _dynamic_workflow_parameter_source(step["withParam"])
                    if dynamic_source is not None:
                        with_param_from = dynamic_source
                        expanded = [(name, None)]
                    elif dynamic_input is not None:
                        with_param_input = dynamic_input
                        expanded = [(name, None)]
                    elif dynamic_parameter is not None:
                        with_param_parameter = dynamic_parameter
                        expanded = [(name, None)]
                    else:
                        items = self.literal_items(step["withParam"], f"{step_location}.withParam")
                        if items is None:
                            continue
                        expanded = [(f"{name}[{index}]", item) for index, item in enumerate(items)]
                else:
                    expanded = [(name, None)]
                for expanded_name, item in expanded:
                    nodes[expanded_name] = Node(
                        name=expanded_name,
                        template=str(step.get("template")),
                        arguments=arguments,
                        dependencies=previous,
                        continue_on_failed=continue_on_failed,
                        continue_on_error=continue_on_error,
                        when=when,
                        item=item,
                        with_sequence_spec=with_sequence_spec,
                        with_sequence_sources=with_sequence_sources,
                        with_param_from=with_param_from,
                        with_param_input=with_param_input,
                        with_param_parameter=with_param_parameter,
                        with_sequence_parameters=with_sequence_parameters,
                        with_sequence_inputs=with_sequence_inputs,
                        with_sequence_format_parameter=with_sequence_format_parameter,
                        with_sequence_format_source=with_sequence_format_source,
                        with_sequence_format_input=with_sequence_format_input,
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

    def check_references(
        self,
        text: str,
        location: str,
        *,
        inputs: set[str],
        prefix: str | None,
        results: set[str],
        graph_nodes: set[str],
        item: _ItemScalar | dict[str, _ItemScalar] | None = None,
        allow_dynamic_item: bool = False,
    ) -> None:
        for reference in templating.references(text):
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
                    or (
                        not location.endswith(".when")
                        and not graph_argument
                        and not self.allow_workflow_status
                    )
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
            elif kind[0] in ("tasks", "steps"):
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
                        f"{{{{{reference}}}}} refers to a DAG or Steps template, which has no outputs.result;"
                        " output parameters are planned for Phase 3",
                    )
                elif kind[1] not in results:
                    self.issue(
                        location,
                        f"{{{{{reference}}}}} refers to a {'task' if prefix == 'tasks' else 'step'}"
                        " that has not run before this one",
                    )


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


def _task_result_source(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    match = _TASK_RESULT_REFERENCE.fullmatch(value)
    return None if match is None else match.group(1)


def _step_result_source(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    match = _STEP_RESULT_REFERENCE.fullmatch(value)
    return None if match is None else match.group(1)


def _dynamic_input_source(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    match = _INPUT_PARAMETER_REFERENCE.fullmatch(value)
    return None if match is None else match.group(1)


def _dynamic_workflow_parameter_source(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    match = _DYNAMIC_SEQUENCE_REFERENCE.fullmatch(value)
    if match is None:
        return None
    kind = templating.classify(match.group(1))
    return kind[1] if kind is not None and kind[0] == "workflow" else None


def _dynamic_sequence_sources(
    value: Any, *, prefix: Literal["tasks", "steps"] = "tasks"
) -> dict[Literal["count", "start", "end"], str] | None:
    if not isinstance(value, Mapping):
        return None
    fields: tuple[Literal["count", "start", "end"], ...] = ("count", "start", "end")
    sources: dict[Literal["count", "start", "end"], str] = {}
    for field in fields:
        if field not in value:
            continue
        source = _task_result_source(value[field]) if prefix == "tasks" else _step_result_source(value[field])
        if source is not None:
            sources[field] = source
    return sources or None


def _dynamic_sequence_parameters(value: Any) -> dict[Literal["count", "start", "end"], str] | None:
    if not isinstance(value, Mapping):
        return None
    fields: tuple[Literal["count", "start", "end"], ...] = ("count", "start", "end")
    parameters: dict[Literal["count", "start", "end"], str] = {}
    for field in fields:
        if field not in value or not isinstance(value[field], str):
            continue
        match = _DYNAMIC_SEQUENCE_REFERENCE.fullmatch(value[field])
        if match is None:
            continue
        reference = match.group(1)
        kind = templating.classify(reference)
        if kind is not None and kind[0] == "workflow":
            parameters[field] = kind[1]
    return parameters or None


def _dynamic_sequence_inputs(value: Any) -> dict[Literal["count", "start", "end"], str] | None:
    if not isinstance(value, Mapping):
        return None
    fields: tuple[Literal["count", "start", "end"], ...] = ("count", "start", "end")
    inputs: dict[Literal["count", "start", "end"], str] = {}
    for field in fields:
        if field not in value:
            continue
        input_name = _dynamic_input_source(value[field])
        if input_name is not None:
            inputs[field] = input_name
    return inputs or None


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
