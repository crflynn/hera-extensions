"""Dynamic sequence bounds adapted from Hera's pinned with_sequence example.

The upstream example's dynamic start can produce a descending range. This fixture
uses ascending bounds to match the local runner's supported sequence contract.
Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/with_sequence.py
"""

from hera.workflows import DAG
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
def finish():
    print("done")


with Workflow(generate_name="hera-dynamic-dag-with-sequence-bounds-", entrypoint="d") as workflow:
    with DAG(name="d"):
        generated = gen_num(name="t1")
        dynamic_start = say(
            name="start-range",
            with_sequence=Sequence(start=generated.result, end="4", format="item-%02d"),
            arguments={"message": "{{item}}"},
        )
        dynamic_end = say(
            name="end-range",
            with_sequence=Sequence(start="0", end=generated.result),
            arguments={"message": "{{item}}"},
        )
        finished = finish(name="finish")
        generated >> [dynamic_start, dynamic_end]
        [dynamic_start, dynamic_end] >> finished
