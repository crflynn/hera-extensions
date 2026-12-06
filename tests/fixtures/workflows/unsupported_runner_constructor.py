"""A script that uses Hera's runner constructor, which the runner does not support yet."""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script


@script(constructor="runner")
def identity(a: int) -> int:
    return a


with Workflow(generate_name="unsupported-runner-constructor-", entrypoint="main") as workflow:
    with DAG(name="main"):
        identity(name="runner-task", arguments={"a": 1})
