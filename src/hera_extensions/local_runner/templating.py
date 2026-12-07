"""The subset of Argo `{{...}}` variable substitution that the runner supports.

- `item` and `item.<key>` in arguments of a Steps task expanded by static `withItems`
- `inputs.parameters.<name>`
- `workflow.parameters.<name>`
- `tasks.<name>.outputs.result` in DAG templates
- `steps.<name>.outputs.result` in Steps templates
- `workflow.status` in inline Script sources, DAG/Steps `when` conditions, and graph task arguments
- direct variable-reference expression tags in inline Script sources and graph task arguments
- direct task/step status expression references in graph task arguments
- `tasks.<name>.status` and `steps.<name>.status` in `when` conditions and graph task arguments

Other expression tags and all other variables are not supported.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping

_TAG = re.compile(r"\{\{(.*?)\}\}", re.DOTALL)
_NAME = r"[A-Za-z0-9_][A-Za-z0-9_.-]*"
_INPUT = re.compile(rf"inputs\.parameters\.({_NAME})")
_WORKFLOW = re.compile(rf"workflow\.parameters\.({_NAME})")
_RESULT = re.compile(rf"(tasks|steps)\.({_NAME})\.outputs\.result")
_STATUS = re.compile(rf"(tasks|steps)\.({_NAME})\.status")

_EXPRESSION_IDENTIFIER = r"[A-Za-z_][A-Za-z0-9_]*"
_DIRECT_EXPRESSION_REFERENCE = re.compile(
    rf"(?:inputs\.parameters\.{_EXPRESSION_IDENTIFIER}|"
    rf"workflow\.parameters\.{_EXPRESSION_IDENTIFIER}|workflow\.status|"
    rf"(?:tasks|steps)\.{_EXPRESSION_IDENTIFIER}\.outputs\.result|"
    rf"(?:tasks|steps)\.{_EXPRESSION_IDENTIFIER}\.status|"
    rf"item(?:\.{_EXPRESSION_IDENTIFIER})?)"
)


class TemplateError(Exception):
    """A `{{...}}` reference cannot be resolved."""


def parameter_value(value: object) -> str:
    """Return a parameter value as Argo stores it: strings as-is, everything else JSON-encoded, as Hera does."""
    return value if isinstance(value, str) else json.dumps(value)


def references(text: str) -> list[str]:
    """Return the stripped contents of every `{{...}}` tag in `text`."""
    return [match.group(1).strip() for match in _TAG.finditer(text)]


def direct_expression_reference(reference: str) -> str | None:
    """Return a directly referenced variable in a supported expression tag."""
    if not reference.startswith("="):
        return None
    expression = reference[1:].strip()
    return expression if _DIRECT_EXPRESSION_REFERENCE.fullmatch(expression) else None


def classify(reference: str) -> tuple[str, str] | tuple[str, str, str] | None:
    """Classify a simple reference as an input, workflow parameter, task/step result, or task/step status."""
    if match := _INPUT.fullmatch(reference):
        return ("input", match.group(1))
    if match := _WORKFLOW.fullmatch(reference):
        return ("workflow", match.group(1))
    if match := _RESULT.fullmatch(reference):
        return (match.group(1), match.group(2), "result")
    if match := _STATUS.fullmatch(reference):
        return (match.group(1), match.group(2), "status")
    return None


def substitute(text: str, values: Mapping[str, str]) -> str:
    """Replace each `{{reference}}` in `text` with `values[reference]`."""

    def replace(match: re.Match[str]) -> str:
        reference = match.group(1).strip()
        if reference.startswith("="):
            direct_reference = direct_expression_reference(reference)
            if direct_reference is None:
                raise TemplateError(f"unsupported expression tag {{{{{reference}}}}}")
            reference = direct_reference
        try:
            return values[reference]
        except KeyError:
            raise TemplateError(f"unresolved reference {{{{{reference}}}}}") from None

    return _TAG.sub(replace, text)
