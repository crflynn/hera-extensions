"""A Hera runner-constructor script with a custom annotated output directory."""

from typing import Annotated

from hera.workflows import DAG
from hera.workflows import Parameter
from hera.workflows import Workflow
from hera.workflows import script
from hera.workflows.script import RunnerScriptConstructor


@script(constructor=RunnerScriptConstructor(outputs_directory="/tmp/custom-hera-outputs"))
def identity(a: int) -> Annotated[int, Parameter(name="value")]:
    return a


with Workflow(generate_name="unsupported-runner-outputs-", entrypoint="main") as workflow:
    with DAG(name="main"):
        identity(name="runner-task", arguments={"a": 1})
