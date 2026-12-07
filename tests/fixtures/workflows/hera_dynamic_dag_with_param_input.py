"""DAG withParam over a workflow parameter and DAG input, adapted from Hera's loops_param_argument example.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/upstream/loops_param_argument.py
"""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script
from hera.workflows.models import Arguments
from hera.workflows.models import Inputs
from hera.workflows.models import Parameter


@script()
def consume(image: str, tag: str):
    print(f"{image}:{tag}")


with Workflow(
    generate_name="hera-dynamic-dag-param-input-",
    entrypoint="loop-param-arg-example",
    arguments=Arguments(
        parameters=[
            Parameter(
                name="os-list",
                value='[{"image":"debian","tag":"9.1"},{"image":"alpine","tag":"3.6"}]',
            )
        ]
    ),
) as workflow:
    with DAG(
        name="loop-param-arg-example",
        inputs=Inputs(parameters=[Parameter(name="os-list")]),
    ):
        consume(
            name="workflow-parameter",
            with_param="{{workflow.parameters.os-list}}",
            arguments={"image": "{{item.image}}", "tag": "{{item.tag}}"},
        )
        consume(
            name="dag-input",
            with_param="{{inputs.parameters.os-list}}",
            arguments={"image": "{{item.image}}", "tag": "{{item.tag}}"},
        )
