"""Static DAG fan-out adapted from pinned Hera loop and DAG examples.

The loop example's static scalar and object with_items values are combined
with the producer/dependent task structure from dynamic_fanout.py.
The object fan-out also filters one item by its `state` field.
Sources:
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/basic_fanout.py
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/dynamic_fanout.py
"""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script


@script()
def generate():
    print("ready")


@script()
def print_message(message: str):
    print(message)


@script()
def print_conditional_message(state: str, message: str):
    print(message)


@script()
def finish():
    print("done")


with Workflow(generate_name="hera-static-dag-with-items-", entrypoint="d") as workflow:
    with DAG(name="d"):
        generated = generate(name="generate")
        scalar_items = print_message(
            name="scalar-items",
            arguments={"message": "{{item}}"},
            with_items=["hello world", "goodbye world"],
        )
        object_items = print_message(
            name="object-items",
            arguments={"message": "{{item.message}}"},
            with_items=[{"message": "hello object"}, {"message": "goodbye object"}],
        )
        conditional_items = print_conditional_message(
            name="conditional-items",
            with_items=[
                {"state": "skip", "message": "skip object"},
                {"state": "run", "message": "run object"},
            ],
            when="{{item.state}} == run",
        )
        finished = finish(name="finish")
        generated >> scalar_items
        generated >> object_items
        scalar_items >> finished
        object_items >> finished
