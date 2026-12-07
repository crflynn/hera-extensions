"""Dynamic Steps sequence count from an input, adapted from Hera's loops_sequence example.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/upstream/loops_sequence.py
"""

from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script
from hera.workflows.models import Inputs
from hera.workflows.models import Parameter
from hera.workflows.models import Sequence


@script()
def say(message: str):
    print(message)


@script()
def generate_count():
    print("3")


@script()
def finish():
    print("done")


with Workflow(
    generate_name="hera-dynamic-steps-sequence-input-",
    entrypoint="s",
    arguments={"count": "3", "start": "200", "format": "item-%02d"},
) as workflow:
    with Steps(
        name="s",
        inputs=Inputs(parameters=[Parameter(name="count"), Parameter(name="start"), Parameter(name="format")]),
    ):
        say(
            name="sequence-param",
            with_sequence=Sequence(count="{{inputs.parameters.count}}", start="{{inputs.parameters.start}}"),
            arguments={"message": "{{item}}"},
        )
        say(
            name="sequence-input-format",
            with_sequence=Sequence(
                count="{{inputs.parameters.count}}",
                start="{{inputs.parameters.start}}",
                format="{{inputs.parameters.format}}",
            ),
            arguments={"message": "{{item}}"},
        )
        say(
            name="sequence-format",
            with_sequence=Sequence(
                count="3",
                start="2",
                format="{{inputs.parameters.format}}",
            ),
            arguments={"message": "{{item}}"},
        )
        generated_count = generate_count(name="generate-count")
        say(
            name="mixed-source-bounds-format",
            with_sequence=Sequence(
                count=generated_count.result,
                start="{{inputs.parameters.start}}",
                format="{{workflow.parameters.format}}",
            ),
            arguments={"message": "{{item}}"},
        )
        finish(name="finish")
