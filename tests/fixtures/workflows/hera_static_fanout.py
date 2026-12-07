"""Deterministic static-item fan-out adapted from Hera's pinned basic_fanout example.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/basic_fanout.py
"""

from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script


@script()
def print_message(message):
    print(message)


with Workflow(generate_name="hera-static-fanout-", entrypoint="loop-example") as workflow:
    with Steps(name="loop-example"):
        print_message(
            name="print-message-loop-with-items-list",
            arguments={"message": "{{item}}"},
            with_items=["hello world", "goodbye world"],
        )
        print_message(
            name="print-message-loop-with-items-dict",
            with_items=[
                {"message": "hello world"},
                {"message": "goodbye world"},
            ],
        )
        print_message(
            name="print-message-loop-with-items-integers",
            arguments={"message": "{{item}}"},
            with_items=[1, 2],
        )
        print_message(
            name="print-message-loop-with-items-booleans",
            arguments={"message": "{{item}}"},
            with_items=[True, False],
        )
        print_message(
            name="print-message-loop-with-items-floats",
            arguments={"message": "{{item}}"},
            with_items=[1.5, 2.25],
        )
        print_message(
            name="print-message-loop-with-items-mixed-scalars",
            arguments={"message": "{{item}}"},
            with_items=["hello", 3, True, 1.5],
        )
