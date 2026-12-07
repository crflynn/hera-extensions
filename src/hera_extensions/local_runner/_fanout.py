"""Normalize supported fan-out fields and validate their static or resolved items."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from typing import Literal
from typing import TypedDict

from hera_extensions.local_runner import templating

ItemScalar = str | int | bool | float
SequenceBound = Literal["count", "start", "end"]
_ReferenceKind = Literal["result", "workflow", "input"]
_SEQUENCE_BOUNDS: tuple[SequenceBound, ...] = ("count", "start", "end")
_SEQUENCE_KEYS = {"count", "end", "format", "start"}
_MAX_DYNAMIC_PARAM_ITEMS = 10_000
_MAX_SEQUENCE_ITEMS = 10_000
_MAX_SEQUENCE_INTEGER = 2**63 - 1
_SEQUENCE_INTEGER = re.compile(r"[0-9]+\Z")
_MAX_SEQUENCE_FORMAT_WIDTH = 64
_SEQUENCE_FORMAT = re.compile(r"([^%]*)%(0?)([1-9][0-9]*)?([dX])([^%]*)\Z")
_DYNAMIC_REFERENCE = re.compile(r"\s*\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}\s*\Z")
_RESULT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


class FanoutError(ValueError):
    def __init__(self, message: str, *, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


class DynamicFields(TypedDict):
    """The existing Node keyword fields that carry dynamic fan-out references."""

    with_param_from: str | None
    with_param_input: str | None
    with_param_parameter: str | None
    with_sequence_spec: dict[str, Any] | None
    with_sequence_sources: dict[SequenceBound, str] | None
    with_sequence_parameters: dict[SequenceBound, str] | None
    with_sequence_inputs: dict[SequenceBound, str] | None
    with_sequence_format_parameter: str | None
    with_sequence_format_source: str | None
    with_sequence_format_input: str | None


NO_DYNAMIC_FIELDS = DynamicFields(
    with_param_from=None,
    with_param_input=None,
    with_param_parameter=None,
    with_sequence_spec=None,
    with_sequence_sources=None,
    with_sequence_parameters=None,
    with_sequence_inputs=None,
    with_sequence_format_parameter=None,
    with_sequence_format_source=None,
    with_sequence_format_input=None,
)


@dataclass(frozen=True, slots=True)
class Fanout:
    field: str | None = None
    items: list[Any] | None = None
    dynamic: DynamicFields | None = None


_NO_FANOUT = Fanout()


def _is_supported_item_scalar(value: Any) -> bool:
    return isinstance(value, str) or type(value) in (int, bool) or (type(value) is float and math.isfinite(value))


def _is_supported_item(value: Any) -> bool:
    return _is_supported_item_scalar(value) or (
        isinstance(value, Mapping)
        and all(isinstance(key, str) and _is_supported_item_scalar(item) for key, item in value.items())
    )


def _is_supported_item_list(value: Any) -> bool:
    return isinstance(value, list) and all(_is_supported_item(item) for item in value)


def dynamic_param_items(value: str) -> list[Any]:
    try:
        items = json.loads(value)
    except (ValueError, RecursionError) as error:
        raise FanoutError(f"withParam result is not valid JSON: {error}") from error
    if not _is_supported_item_list(items):
        raise FanoutError(
            "withParam result must be a JSON array of supported scalar values or objects with supported scalar fields"
        )
    if len(items) > _MAX_DYNAMIC_PARAM_ITEMS:
        raise FanoutError(f"withParam result cannot contain more than {_MAX_DYNAMIC_PARAM_ITEMS:,} items")
    return items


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


def sequence_items(sequence: Mapping[str, Any], *, dynamic: bool = False) -> list[int | str]:
    format_match = None
    format_spec = None
    if "format" in sequence:
        format_value = sequence["format"]
        format_match = _SEQUENCE_FORMAT.fullmatch(format_value) if isinstance(format_value, str) else None
        if format_match is None:
            raise FanoutError(
                "only one integer %d or %X directive with literal text is supported",
                field="format",
            )
        zero_pad, width, kind = format_match.group(2, 3, 4)
        if (zero_pad and width is None) or (
            width is not None and (len(width) > 2 or int(width) > _MAX_SEQUENCE_FORMAT_WIDTH)
        ):
            raise FanoutError(f"format width must be between 1 and {_MAX_SEQUENCE_FORMAT_WIDTH}", field="format")
        format_spec = f"{zero_pad}{width or ''}{kind}"

    has_count = "count" in sequence
    has_end = "end" in sequence
    if has_count == has_end:
        raise FanoutError("specify exactly one of count or end")

    start = _sequence_integer(sequence.get("start", "0"))
    limit_name = "count" if has_count else "end"
    limit = _sequence_integer(sequence.get(limit_name))
    if start is None or limit is None:
        raise FanoutError("start and count/end must be non-negative 64-bit integers")

    if has_count:
        count = limit
    else:
        if limit < start:
            raise FanoutError("end must be greater than or equal to start")
        count = limit - start + 1

    if count > _MAX_SEQUENCE_ITEMS:
        kind = "dynamic" if dynamic else "static"
        raise FanoutError(f"{kind} withSequence cannot expand more than {_MAX_SEQUENCE_ITEMS:,} items")
    if count and start + count - 1 > _MAX_SEQUENCE_INTEGER:
        raise FanoutError("sequence values must fit in a non-negative 64-bit integer")
    if format_match is None:
        return list(range(start, start + count))
    prefix, _, _, _, suffix = format_match.groups()
    return [f"{prefix}{value:{format_spec}}{suffix}" for value in range(start, start + count)]


def _dynamic_reference(value: Any, prefix: Literal["tasks", "steps"]) -> tuple[_ReferenceKind, str] | None:
    match = _DYNAMIC_REFERENCE.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        return None
    kind = templating.classify(match.group(1))
    if kind is None:
        return None
    if kind[0] == "input":
        return "input", kind[1]
    if kind[0] == "workflow":
        return "workflow", kind[1]
    if len(kind) == 3 and kind[0] == prefix and kind[2] == "result" and _RESULT_NAME.fullmatch(kind[1]):
        return "result", kind[1]
    return None


def _sequence_fanout(
    value: Any,
    prefix: Literal["tasks", "steps"],
    location: str,
    issue: Callable[[str, str], None],
) -> Fanout | None:
    if not isinstance(value, Mapping):
        issue(location, f"expected an object, got {type(value).__name__}")
        return None

    bounds: dict[_ReferenceKind, dict[SequenceBound, str]] = {}
    dynamic_fields: set[SequenceBound] = set()
    for field in _SEQUENCE_BOUNDS:
        if field in value and (reference := _dynamic_reference(value[field], prefix)) is not None:
            kind, name = reference
            bounds.setdefault(kind, {})[field] = name
            dynamic_fields.add(field)
    format_reference = _dynamic_reference(value.get("format"), prefix)
    if len(dynamic_fields) > 2:
        issue(location, "at most two dynamic sequence bounds are supported")
        return None

    # Substitute representative values to validate everything that can be checked in the plan.
    sequence = dict(value)
    if format_reference is not None:
        sequence["format"] = "%d"
    if "count" in dynamic_fields:
        sequence["count"] = "1"
    if "start" in dynamic_fields:
        sequence["start"] = "0" if "end" in dynamic_fields else sequence.get("end", "0")
    if "end" in dynamic_fields:
        sequence["end"] = "0" if "start" in dynamic_fields else sequence.get("start", "0")
    for field in sequence:
        if field not in _SEQUENCE_KEYS:
            issue(f"{location}.{field}", "field is not supported by the local runner")
    try:
        items = sequence_items(sequence)
    except FanoutError as error:
        issue(f"{location}.{error.field}" if error.field is not None else location, str(error))
        return None
    if not dynamic_fields and format_reference is None:
        return Fanout(field="withSequence", items=items)

    dynamic = NO_DYNAMIC_FIELDS.copy()
    dynamic["with_sequence_spec"] = dict(value)
    dynamic["with_sequence_sources"] = bounds.get("result")
    dynamic["with_sequence_parameters"] = bounds.get("workflow")
    dynamic["with_sequence_inputs"] = bounds.get("input")
    if format_reference is not None:
        kind, name = format_reference
        if kind == "result":
            dynamic["with_sequence_format_source"] = name
        elif kind == "workflow":
            dynamic["with_sequence_format_parameter"] = name
        else:
            dynamic["with_sequence_format_input"] = name
    return Fanout(dynamic=dynamic)


def normalize_fanout(
    value: Mapping[str, Any],
    *,
    prefix: Literal["tasks", "steps"],
    location: str,
    issue: Callable[[str, str], None],
) -> Fanout | None:
    """Parse a task or step's fan-out fields; return `None` for invalid fan-out."""
    if sum(field in value for field in ("withItems", "withParam", "withSequence")) > 1:
        issue(location, "withItems, withParam, and withSequence cannot be used together")
        return None
    if "withItems" in value:
        items = value["withItems"]
        if not _is_supported_item_list(items):
            issue(
                f"{location}.withItems",
                "only static lists of supported scalar values or objects with supported scalar fields are supported",
            )
            return None
        return Fanout(field="withItems", items=items)
    if "withParam" in value:
        parameter = value["withParam"]
        reference = _dynamic_reference(parameter, prefix)
        if reference is not None:
            kind, name = reference
            dynamic = NO_DYNAMIC_FIELDS.copy()
            if kind == "result":
                dynamic["with_param_from"] = name
            elif kind == "workflow":
                dynamic["with_param_parameter"] = name
            else:
                dynamic["with_param_input"] = name
            return Fanout(dynamic=dynamic)
        try:
            items = json.loads(parameter) if isinstance(parameter, str) else None
        except (ValueError, RecursionError):
            items = None
        if not _is_supported_item_list(items):
            issue(
                f"{location}.withParam",
                "only literal JSON arrays of supported scalar values or objects with "
                "supported scalar fields are supported",
            )
            return None
        return Fanout(field="withParam", items=items)
    if "withSequence" in value:
        return _sequence_fanout(value["withSequence"], prefix, f"{location}.withSequence", issue)
    return _NO_FANOUT
