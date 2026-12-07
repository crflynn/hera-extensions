"""Multiple dynamic DAG sequence bounds adapted from Hera's sequence examples.

Sources:
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/upstream/withsequence_nested_result.py
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/upstream/loops_sequence.py
"""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script
from hera.workflows.models import Sequence


@script()
def gen_start():
    print("2")


@script()
def gen_end():
    print("4")


@script()
def gen_count():
    print("3")


@script()
def say(message: str):
    print(message)


with Workflow(generate_name="hera-dynamic-dag-sequence-multiple-bounds-", entrypoint="d") as workflow:
    with DAG(name="d"):
        start = gen_start(name="start")
        end = gen_end(name="end")
        count = gen_count(name="count")
        start_end_range = say(
            name="start-end-range",
            with_sequence=Sequence(start=start.result, end=end.result, format="item-%02d"),
            arguments={"message": "{{item}}"},
        )
        start_count_range = say(
            name="start-count-range",
            with_sequence=Sequence(start=start.result, count=count.result, format="item-%02d"),
            arguments={"message": "{{item}}"},
        )
        start >> [end, count, start_end_range, start_count_range]
        end >> start_end_range
        count >> start_count_range
