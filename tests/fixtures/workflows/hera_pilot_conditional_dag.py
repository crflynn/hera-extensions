"""Adapted from the Hera example pinned in the local runner adoption pilot.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/dags/conditional_dag_parameter_output.py
"""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script


@script()
def heads():
    print("heads")


@script()
def tails():
    print("tails")


@script()
def flip_coin(side: str):
    print(side)


with Workflow(generate_name="dag-conditional-parameter-", entrypoint="main", arguments={"side": "heads"}) as workflow:
    with DAG(name="main"):
        flip = flip_coin(name="flip-coin", arguments={"side": "{{workflow.parameters.side}}"})
        # Read the selected leaf's result instead of defining an expression-valued DAG output.
        heads(name="heads").on_other_result(flip, "heads")
        tails(name="tails").on_other_result(flip, "tails")
