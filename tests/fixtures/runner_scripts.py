"""Hera runner-constructor scripts shared by the fixture workflows.

Hera's runner imports these functions by module path, parses each input with the function's type annotations,
and prints the return value: strings as-is, other values as JSON.
"""

from typing import Annotated

from hera.workflows import Parameter
from hera.workflows import script
from hera.workflows.io import Output


@script(constructor="runner")
def double(a: int) -> int:
    """Return `2 * a`."""
    return 2 * a


@script(constructor="runner")
def describe(label: str, values: list[int]) -> dict:
    """Return a JSON object built from a string and a parsed JSON list."""
    return {"label": label, "total": sum(values)}


@script(constructor="runner")
def fail_loudly(message: str = "boom") -> int:
    """Raise, so the task fails with a traceback in stderr."""
    raise RuntimeError(message)


@script(constructor="runner")
def named_values(a: int) -> Annotated[list[int], Parameter(name="values")]:
    return [a, 2 * a]


class Report(Output):
    values: list[int]
    ready: bool


@script(constructor="runner")
def named_report(a: int) -> Report:
    return Report(values=[a, 2 * a], ready=True, result="report")
