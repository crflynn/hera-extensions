"""Dynamic DAG `withSequence.count` adapted from Hera's pinned sequence example.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/with_sequence.py
"""

from hera.workflows import DAG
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


with Workflow(generate_name="hera-dynamic-dag-with-sequence-", entrypoint="d") as workflow:
    with DAG(name="d"):
        generated = gen_num(name="t1")
        counted = say(
            name="t2",
            with_sequence=Sequence(count=generated.result, start="0"),
            arguments={"message": "{{item}}"},
        )
        finished = finish(name="finish")
        generated >> counted
        counted >> finished
