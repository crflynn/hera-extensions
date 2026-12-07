"""The subset of Argo `{{...}}` variable substitution that the runner supports.

- `item` and `item.<key>` in arguments of a Steps task expanded by static `withItems`
- `inputs.parameters.<name>`
- `workflow.parameters.<name>`
- `tasks.<name>.outputs.result` in DAG templates
- `steps.<name>.outputs.result` in Steps templates
- `workflow.status` in inline Script sources, DAG/Steps `when` conditions, and onExit graph task arguments

Expression tags (`{{=...}}`) and all other variables are not supported.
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


class TemplateError(Exception):
    """A `{{...}}` reference cannot be resolved."""


def parameter_value(value: object) -> str:
    """Return a parameter value as Argo stores it: strings as-is, everything else JSON-encoded, as Hera does."""
    return value if isinstance(value, str) else json.dumps(value)


def references(text: str) -> list[str]:
    """Return the stripped contents of every `{{...}}` tag in `text`."""
    return [match.group(1).strip() for match in _TAG.finditer(text)]


def classify(reference: str) -> tuple[str, str] | tuple[str, str, str] | None:
    """Classify a reference as `("input", name)`, `("workflow", name)`, or `(kind, task, "result")`.

    Return `None` for references outside the supported subset.
    """
    if match := _INPUT.fullmatch(reference):
        return ("input", match.group(1))
    if match := _WORKFLOW.fullmatch(reference):
        return ("workflow", match.group(1))
    if match := _RESULT.fullmatch(reference):
        return (match.group(1), match.group(2), "result")
    return None


def substitute(text: str, values: Mapping[str, str]) -> str:
    """Replace each `{{reference}}` in `text` with `values[reference]`."""

    def replace(match: re.Match[str]) -> str:
        reference = match.group(1).strip()
        try:
            return values[reference]
        except KeyError:
            raise TemplateError(f"unresolved reference {{{{{reference}}}}}") from None

    return _TAG.sub(replace, text)
