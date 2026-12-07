"""Hera task result-passing example, adapted from its upstream example.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/docs/examples/workflows/dags/passing_task_result.md
"""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script


@script()
def produce():
    print(42)


@script()
def consume(value):
    print(value)


with Workflow(generate_name="hera-example-task-result-", entrypoint="main") as workflow:
    with DAG(name="main"):
        produced = produce(name="produce")
        consumed = consume(name="consume", arguments={"value": produced.result})
        produced >> consumed
