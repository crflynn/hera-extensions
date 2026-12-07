"""Dynamic Steps sequence count adapted from Hera's pinned loops_sequence example.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/upstream/loops_sequence.py
"""

from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script
from hera.workflows.models import Sequence


@script()
def say(message: str):
    print(message)


@script()
def finish():
    print("done")


with Workflow(
    generate_name="hera-dynamic-steps-sequence-parameter-",
    entrypoint="s",
    arguments={"count": "3", "start": "200", "format": "item-%02d"},
) as workflow:
    with Steps(name="s"):
        say(
            name="sequence-param",
            with_sequence=Sequence(count="{{workflow.parameters.count}}", start="{{workflow.parameters.start}}"),
            arguments={"message": "{{item}}"},
        )
        say(
            name="sequence-param-format",
            with_sequence=Sequence(
                count="{{workflow.parameters.count}}",
                start="{{workflow.parameters.start}}",
                format="{{workflow.parameters.format}}",
            ),
            arguments={"message": "{{item}}"},
        )
        finish(name="finish")
