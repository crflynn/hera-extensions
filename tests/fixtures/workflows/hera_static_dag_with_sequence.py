"""Static DAG sequence adapted from Hera's pinned with_sequence example.

The dynamic task-result bounds are replaced with literals so the sequence
can be expanded before execution.
Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/with_sequence.py
"""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script
from hera.workflows.models import Sequence


@script()
def gen_num():
    print("ready")


@script()
def say(message: str):
    print(message)


@script()
def finish():
    print("done")


with Workflow(generate_name="hera-static-dag-with-sequence-", entrypoint="d") as workflow:
    with DAG(name="d"):
        generated = gen_num(name="t1")
        counted = say(
            name="t2",
            with_sequence=Sequence(count=3, start="1"),
            arguments={"message": "{{item}}"},
        )
        formatted = say(
            name="t3",
            with_sequence=Sequence(start="1", end="3", format="2020-05-%02X"),
            arguments={"message": "{{item}}"},
        )
        finished = finish(name="finish")
        generated >> [counted, formatted]
        counted >> finished
        formatted >> finished
