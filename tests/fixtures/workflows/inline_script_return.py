"""An inline script that returns a value.

Hera compiles the body to a top-level `return`, which is a SyntaxError, so this also fails in Argo.
The runner rejects it before any task runs.
"""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script


@script()
def returns_value(a: int):
    return a


with Workflow(generate_name="inline-script-return-", entrypoint="main") as workflow:
    with DAG(name="main"):
        returns_value(name="returns", arguments={"a": 1})
