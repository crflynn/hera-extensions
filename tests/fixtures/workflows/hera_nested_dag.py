"""Hera nested DAG example, adapted from its upstream example.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/dags/inner_dag.py
"""

from hera.workflows import DAG
from hera.workflows import Parameter
from hera.workflows import Workflow
from hera.workflows import script


@script()
def label(name: str):
    print(f"task:{name}")


with Workflow(generate_name="hera-example-nested-dag-", entrypoint="calling-dag") as workflow:
    with DAG(name="inner", inputs=Parameter(name="call-label")) as inner:
        label(name="first", arguments={"name": "first-{{inputs.parameters.call-label}}"})
        label(name="second", arguments={"name": "second-{{inputs.parameters.call-label}}"})

    with DAG(name="calling-dag"):
        first = inner(name="call-one", arguments={"call-label": "one"})
        second = inner(name="call-two", arguments={"call-label": "two"})
        first >> second
