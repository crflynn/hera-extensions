"""A Hera runner-constructor script with an annotated output parameter.

Hera writes `outputs.parameters` and a `hera__outputs_directory` environment variable.
Output parameters are a Phase 3 feature, so the runner rejects the workflow.
"""

from typing import Annotated

from hera.workflows import DAG
from hera.workflows import Parameter
from hera.workflows import Workflow
from hera.workflows import script


@script(constructor="runner")
def identity(a: int) -> Annotated[int, Parameter(name="value")]:
    return a


with Workflow(generate_name="unsupported-runner-outputs-", entrypoint="main") as workflow:
    with DAG(name="main"):
        identity(name="runner-task", arguments={"a": 1})
