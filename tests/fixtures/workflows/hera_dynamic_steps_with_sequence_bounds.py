"""Dynamic Steps sequence bounds adapted from Hera's pinned with_sequence example.

The start and end values come from a script in an earlier Steps group.
Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/with_sequence.py
"""

from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script
from hera.workflows.models import Sequence


@script()
def gen_num():
    print("2")


@script()
def say(message: str):
    print(message)


@script()
def gen_end():
    print("4")


@script()
def gen_count():
    print("3")


@script()
def finish():
    print("done")


with Workflow(generate_name="hera-dynamic-steps-with-sequence-bounds-", entrypoint="s") as workflow:
    with Steps(name="s"):
        generated = gen_num(name="t1")
        say(
            name="start-range",
            with_sequence=Sequence(start=generated.result, end="4", format="item-%02d"),
            arguments={"message": "{{item}}"},
        )
        generated_end = gen_num(name="t2")
        say(
            name="end-range",
            with_sequence=Sequence(start="0", end=generated_end.result),
            arguments={"message": "{{item}}"},
        )
        generated_start = gen_num(name="t3")
        generated_end = gen_end(name="t4")
        say(
            name="start-end-range",
            with_sequence=Sequence(start=generated_start.result, end=generated_end.result, format="item-%02d"),
            arguments={"message": "{{item}}"},
        )
        generated_start_for_count = gen_num(name="t5")
        generated_count = gen_count(name="t6")
        say(
            name="start-count-range",
            with_sequence=Sequence(start=generated_start_for_count.result, count=generated_count.result),
            arguments={"message": "{{item}}"},
        )
        finish(name="finish")
