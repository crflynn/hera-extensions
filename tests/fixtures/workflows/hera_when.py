"""Deterministic conditional branches adapted from pinned Hera examples.

Sources:
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/dags/conditional_dag_parameter_output.py
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/dags/dag_input_output.py
"""

from hera.workflows import DAG
from hera.workflows import Parameter
from hera.workflows import Workflow
from hera.workflows import script


@script()
def choose():
    print("heads")


@script()
def heads_branch():
    print("heads branch")


@script()
def tails_branch():
    print("tails branch")


with Workflow(generate_name="when-branch-", entrypoint="main", arguments={"side": "heads"}) as workflow:
    with DAG(name="branch", inputs=Parameter(name="side")) as branch:
        flip = choose(name="flip")
        heads = heads_branch(name="heads", when="{{tasks.flip.outputs.result}} == heads")
        tails = tails_branch(name="tails", when="{{tasks.flip.outputs.result}} == tails")
        not_tails = heads_branch(name="not-tails", when="{{tasks.flip.outputs.result}} != tails")
        flip >> [heads, tails, not_tails]
        workflow_side = heads_branch(name="workflow-side", when="{{workflow.parameters.side}} == heads")
        not_workflow_side = heads_branch(name="not-workflow-side", when="{{workflow.parameters.side}} != heads")
        input_side = heads_branch(name="input-side", when="{{inputs.parameters.side}} == heads")
        not_input_side = heads_branch(name="not-input-side", when="{{inputs.parameters.side}} != heads")
        after_tails = heads_branch(name="after-tails")
        tails >> after_tails
        heads_branch(name="after-skipped", depends="tails.Skipped")
        heads_branch(name="after-omitted", depends="after-tails.Omitted")
    with DAG(name="main"):
        branch(name="choose", arguments={"side": "heads"})
