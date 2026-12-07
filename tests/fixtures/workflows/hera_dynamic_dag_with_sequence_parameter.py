"""Dynamic DAG sequence bounds adapted from Hera's pinned loops_sequence example.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/upstream/loops_sequence.py
"""

from hera.workflows import DAG
from hera.workflows import Parameter
from hera.workflows import Workflow
from hera.workflows import script
from hera.workflows.models import Sequence


@script()
def say(message: str):
    print(message)


with Workflow(
    generate_name="hera-dynamic-dag-sequence-parameter-",
    entrypoint="d",
    arguments={"count": "3", "start": "2", "format": "item-%02d"},
) as workflow:
    with DAG(
        name="d",
        inputs=[Parameter(name="count"), Parameter(name="start"), Parameter(name="format")],
    ):
        say(
            name="workflow-parameter",
            with_sequence=Sequence(count="{{workflow.parameters.count}}", start="200"),
            arguments={"message": "{{item}}"},
        )
        say(
            name="workflow-bounds",
            with_sequence=Sequence(
                count="{{workflow.parameters.count}}",
                start="{{workflow.parameters.start}}",
            ),
            arguments={"message": "{{item}}"},
        )
        say(
            name="workflow-bounds-format",
            with_sequence=Sequence(
                count="{{workflow.parameters.count}}",
                start="{{workflow.parameters.start}}",
                format="{{workflow.parameters.format}}",
            ),
            arguments={"message": "{{item}}"},
        )
        say(
            name="dag-input",
            with_sequence=Sequence(count="{{inputs.parameters.count}}", start="200"),
            arguments={"message": "{{item}}"},
        )
        say(
            name="dag-input-bounds",
            with_sequence=Sequence(
                count="{{inputs.parameters.count}}",
                start="{{inputs.parameters.start}}",
            ),
            arguments={"message": "{{item}}"},
        )
        say(
            name="dag-input-bounds-format",
            with_sequence=Sequence(
                count="{{inputs.parameters.count}}",
                start="{{inputs.parameters.start}}",
                format="{{inputs.parameters.format}}",
            ),
            arguments={"message": "{{item}}"},
        )
        say(
            name="workflow-format",
            with_sequence=Sequence(
                count="3",
                start="2",
                format="{{workflow.parameters.format}}",
            ),
            arguments={"message": "{{item}}"},
        )
        say(name="format-source", arguments={"message": "item-%02d"})
        say(
            name="task-result-format",
            depends="format-source.Succeeded",
            with_sequence=Sequence(
                count="3",
                start="2",
                format="{{tasks.format-source.outputs.result}}",
            ),
            arguments={"message": "{{item}}"},
        )
        say(
            name="dag-input-format",
            with_sequence=Sequence(
                count="3",
                start="2",
                format="{{inputs.parameters.format}}",
            ),
            arguments={"message": "{{item}}"},
        )
        say(
            name="mixed-source-bounds-format",
            depends="format-source.Succeeded",
            with_sequence=Sequence(
                count="{{workflow.parameters.count}}",
                start="{{inputs.parameters.start}}",
                format="{{tasks.format-source.outputs.result}}",
            ),
            arguments={"message": "{{item}}"},
        )
