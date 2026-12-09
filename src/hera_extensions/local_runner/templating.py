"""The subset of Argo `{{...}}` variable substitution that the runner supports.

- `item` and `item.<key>` in arguments of a Steps task expanded by static `withItems`
- `inputs.parameters.<name>`
- `workflow.parameters.<name>`
- `tasks.<name>.outputs.result` in DAG templates
- `steps.<name>.outputs.result` in Steps templates
- `tasks.<name>.outputs.parameters.<name>` and `steps.<name>.outputs.parameters.<name>` in graph arguments
- `workflow.status` in inline Script sources, DAG/Steps `when` conditions, and graph task arguments
- direct variable-reference expression tags in inline Script sources and graph task arguments
- expression tags comparing a string parameter to a literal in those same fields
- direct task/step status expression references in graph task arguments
- `tasks.<name>.status` and `steps.<name>.status` in `when` conditions and graph task arguments

Other expression tags and all other variables are not supported.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable

_TAG = re.compile(r"\{\{(.*?)\}\}", re.DOTALL)
PARAMETER_NAME = r"[A-Za-z0-9_][A-Za-z0-9_.-]*"
_INPUT = re.compile(rf"inputs\.parameters\.({PARAMETER_NAME})")
_WORKFLOW = re.compile(rf"workflow\.parameters\.({PARAMETER_NAME})")
_RESULT = re.compile(rf"(tasks|steps)\.({PARAMETER_NAME})\.outputs\.result")
_STATUS = re.compile(rf"(tasks|steps)\.({PARAMETER_NAME})\.status")
_OUTPUT_PARAMETER = re.compile(rf"(tasks|steps)\.([A-Za-z0-9][A-Za-z0-9_-]*)\.outputs\.parameters\.({PARAMETER_NAME})")

_EXPRESSION_IDENTIFIER = r"[A-Za-z_][A-Za-z0-9_]*"
_EXPRESSION = re.compile(
    rf"(?P<reference>(?P<parameter>(?:inputs|workflow)\.parameters\.{_EXPRESSION_IDENTIFIER})|"
    r"""(?P<indexed_scope>inputs|workflow)\.parameters\[(?P<quote>['"])(?P<key>[A-Za-z0-9_-]+)(?P=quote)\]|"""
    rf"workflow\.status|(?:tasks|steps)\.{_EXPRESSION_IDENTIFIER}\.(?:outputs\.result|status)|"
    rf"item(?:\.{_EXPRESSION_IDENTIFIER})?)"
    r"""(?:\s*(?P<operator>==|!=)\s*(?P<literal>'[^'\r\n\\]*'|"[^"\r\n\\]*"))?"""
)


class TemplateError(Exception):
    """A `{{...}}` reference cannot be resolved."""


def parameter_value(value: object) -> str:
    """Return a parameter value as Argo stores it: strings as-is, everything else JSON-encoded, as Hera does."""
    return value if isinstance(value, str) else json.dumps(value)


def references(text: str) -> list[str]:
    """Return the stripped contents of every `{{...}}` tag in `text`."""
    return [match.group(1).strip() for match in _TAG.finditer(text)]


def _parse_expression(reference: str) -> re.Match[str] | None:
    match = _EXPRESSION.fullmatch(reference[1:].strip())
    if match is not None and match["operator"] is not None:
        if match["parameter"] is None and match["indexed_scope"] is None:
            return None
    return match


def _reference(match: re.Match[str]) -> str:
    if (scope := match["indexed_scope"]) is not None:
        return f"{scope}.parameters.{match['key']}"
    return match["reference"]


def expression_reference(reference: str) -> str | None:
    """Return the variable reference in a supported expression tag."""
    match = _parse_expression(reference) if reference.startswith("=") else None
    return _reference(match) if match is not None else None


def parameter_comparison(tag: str) -> tuple[str, str, str] | None:
    """Parse a whole expression tag that compares a string parameter to a literal."""
    tag = tag.strip()
    if not tag.startswith("{{=") or (match := _TAG.match(tag)) is None or match.end() != len(tag):
        return None
    expression = _parse_expression(match[1])
    if expression is None or (operator := expression["operator"]) is None:
        return None
    return _reference(expression), operator, expression["literal"][1:-1]


def classify(reference: str) -> tuple[str, str] | tuple[str, str, str] | tuple[str, str, str, str] | None:
    """Classify a simple reference to an input, workflow parameter, or task/step value."""
    if match := _INPUT.fullmatch(reference):
        return ("input", match.group(1))
    if match := _WORKFLOW.fullmatch(reference):
        return ("workflow", match.group(1))
    if match := _OUTPUT_PARAMETER.fullmatch(reference):
        return (match.group(1), match.group(2), "parameter", match.group(3))
    if match := _RESULT.fullmatch(reference):
        return (match.group(1), match.group(2), "result")
    if match := _STATUS.fullmatch(reference):
        return (match.group(1), match.group(2), "status")
    return None


def substitute(text: str, lookup: Callable[[str], str]) -> str:
    """Replace each `{{reference}}` in `text` with its value from `lookup`."""

    def replace(match: re.Match[str]) -> str:
        reference = match.group(1).strip()
        expression = None
        if reference.startswith("="):
            expression = _parse_expression(reference)
            if expression is None:
                raise TemplateError(f"unsupported expression tag {{{{{reference}}}}}")
            reference = _reference(expression)
        try:
            value = lookup(reference)
        except KeyError:
            raise TemplateError(f"unresolved reference {{{{{reference}}}}}") from None
        if expression is not None and (operator := expression["operator"]) is not None:
            equal = value == expression["literal"][1:-1]
            return "true" if equal == (operator == "==") else "false"
        return value

    return _TAG.sub(replace, text)
