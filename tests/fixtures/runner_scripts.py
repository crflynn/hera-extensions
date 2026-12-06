"""Hera runner-constructor scripts shared by the fixture workflows.

Hera's runner imports these functions by module path, parses each input with the function's type annotations,
and prints the return value: strings as-is, other values as JSON.
"""

from hera.workflows import script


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
