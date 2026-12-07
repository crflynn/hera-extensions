"""Shared parsing and graph helpers for offline validation."""

from __future__ import annotations

import re
from collections.abc import Mapping
from collections.abc import Sequence
from typing import Any

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*$")
PARAM_NAME = re.compile(r"^[-A-Za-z0-9_]+$")
VARIABLE = re.compile(r"{{\s*(.*?)\s*}}", re.DOTALL)
METRIC_NAME = re.compile(r"^[A-Za-z0-9_]+$")
TEMPLATE_KINDS = (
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
)


def sequence(value: Any) -> list[Any]:
    """Return a list value, or an empty list for a non-sequence."""
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return list(value)
    return []


def named_values(value: Any) -> dict[str, Mapping[str, Any]]:
    """Index mapping values by their declared string name."""
    result: dict[str, Mapping[str, Any]] = {}
    for item in sequence(value):
        if isinstance(item, Mapping) and isinstance(item.get("name"), str):
            result[item["name"]] = item
    return result


def strings(value: Any, path: str = "workflow"):
    """Yield string leaves and their dotted/indexed manifest locations."""
    if isinstance(value, Mapping):
        for key, child in value.items():
            yield from strings(child, f"{path}.{key}")
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for index, child in enumerate(value):
            yield from strings(child, f"{path}[{index}]")
    elif isinstance(value, str):
        yield path, value


def parse_depends(expression: str) -> list[str] | None:
    """Return referenced task names if an Argo depends expression is token-safe."""
    if not re.fullmatch(r"[A-Za-z0-9_.!&|()\s-]+", expression):
        return None
    names = re.findall(
        r"(?<![A-Za-z0-9_-])([A-Za-z][A-Za-z0-9_-]*)"
        r"(?:\.(?:Succeeded|Failed|Errored|Skipped|Omitted|Daemoned|AnySucceeded|AllFailed))?",
        expression,
    )
    return [name for name in names if name not in {"and", "or", "not"}]


def find_cycle(graph: Mapping[str, set[str]]) -> list[str] | None:
    """Find one directed cycle in a node-to-prerequisites graph."""
    visiting: list[str] = []
    visited: set[str] = set()

    def visit(node: str) -> list[str] | None:
        if node in visiting:
            index = visiting.index(node)
            return [*visiting[index:], node]
        if node in visited:
            return None
        visiting.append(node)
        for dependency in graph.get(node, set()):
            cycle = visit(dependency)
            if cycle:
                return cycle
        visiting.pop()
        visited.add(node)
        return None

    for node in graph:
        cycle = visit(node)
        if cycle:
            return cycle
    return None
