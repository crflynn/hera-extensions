"""Steps `when` conditions adapted from Hera's pinned conditional DAG examples.

Sources:
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/dags/conditional_dag_parameter_output.py
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/dags/dag_input_output.py
"""

from hera.workflows import Parameter
from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script


@script()
def choose():
    print("heads")


@script()
def branch(message: str):
    print(message)


@script()
def finish():
    print("done")


with Workflow(generate_name="hera-steps-when-", entrypoint="s", arguments={"side": "heads"}) as workflow:
    with Steps(name="s", inputs=Parameter(name="side")):
        choose(name="choose")
        branch(
            name="from-step",
            arguments={"message": "step result"},
            when="{{steps.choose.outputs.result}} == heads",
        )
        branch(
            name="skip-step",
            arguments={"message": "should skip"},
            when="{{steps.choose.outputs.result}} == tails",
        )
        branch(
            name="from-input",
            arguments={"message": "step input"},
            when="{{inputs.parameters.side}} == heads",
        )
        branch(
            name="from-workflow",
            arguments={"message": "workflow parameter"},
            when="{{workflow.parameters.side}} == heads",
        )
        branch(
            name="not-tails",
            arguments={"message": "not tails"},
            when="{{steps.choose.outputs.result}} != tails",
        )
        branch(
            name="item-branch",
            arguments={"message": "{{item}}"},
            with_items=["heads", "tails"],
            when="{{item}} == heads",
        )
        branch(
            name="workflow-running",
            arguments={"message": "workflow running"},
            when="{{workflow.status}} == Running",
        )
        branch(
            name="workflow-not-running",
            arguments={"message": "should skip"},
            when="{{workflow.status}} != Running",
        )
        finish(name="finish")
