"""Dynamic Steps sequence adapted from Hera's pinned with_sequence example.

The sequence count comes from a script in the preceding Steps group, and the format
comes from a declared workflow parameter.
Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/with_sequence.py
"""

from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script
from hera.workflows.models import Sequence


@script()
def gen_num():
    print("3")


@script()
def say(message: str):
    print(message)


@script()
def finish():
    print("done")


with Workflow(
    generate_name="hera-dynamic-steps-with-sequence-",
    entrypoint="s",
    arguments={"format": "item-%02d"},
) as workflow:
    with Steps(name="s"):
        generated = gen_num(name="t1")
        counted = say(
            name="t2",
            with_sequence=Sequence(count=generated.result, start="0"),
            arguments={"message": "{{item}}"},
        )
        say(
            name="format-param",
            with_sequence=Sequence(
                count="3",
                start="2",
                format="{{workflow.parameters.format}}",
            ),
            arguments={"message": "{{item}}"},
        )
        finish(name="finish")
