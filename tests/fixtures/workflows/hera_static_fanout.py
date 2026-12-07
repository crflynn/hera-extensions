"""Deterministic static loop fan-out adapted from Hera's pinned examples.

Sources:
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/basic_fanout.py
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/with_sequence.py
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/dynamic_fanout.py
"""

from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script
from hera.workflows.models import Sequence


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
        print_message(
            name="print-message-loop-with-sequence-end",
            arguments={"message": "{{item}}"},
            with_sequence=Sequence(start="1", end="3"),
        )
        print_message(
            name="print-message-loop-with-sequence-count",
            arguments={"message": "{{item}}"},
            with_sequence=Sequence(start="4", count="2"),
        )
        print_message(
            name="print-message-loop-with-sequence-format",
            arguments={"message": "{{item}}"},
            with_sequence=Sequence(start="1", end="3", format="2020-05-%02X"),
        )
        print_message(
            name="print-message-loop-with-param",
            arguments={"message": "{{item}}"},
            with_param='["hello", 2, {"message": "world"}]',
        )
# Hera's builder rejects mixed dictionary/scalar lists; adapt a generated manifest to cover Argo's item shape.
mixed_items_workflow = workflow.to_dict()
loop_template = next(
    template for template in mixed_items_workflow["spec"]["templates"] if template["name"] == "loop-example"
)
mixed_scalar_step = next(
    step
    for group in loop_template["steps"]
    for step in group
    if step["name"] == "print-message-loop-with-items-mixed-scalars"
)
mixed_scalar_step["withItems"] = ["hello", 3, True, 1.5, {"message": "world"}, 2]
