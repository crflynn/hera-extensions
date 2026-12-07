"""Static DAG fan-out adapted from Hera's pinned dynamic_fanout example.

The fixture replaces the generated output with a literal JSON array.
Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/dynamic_fanout.py
"""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script


@script()
def generate():
    print("ready")


@script()
def consume(value: int):
    print(f"Received value: {value}!")


@script()
def finish():
    print("done")


with Workflow(generate_name="hera-static-dag-fanout-", entrypoint="d") as workflow:
    with DAG(name="d"):
        generated = generate(name="generate")
        consumed = consume(name="consume", arguments={"value": "{{item}}"}, with_param="[1, 2, 3]")
        finished = finish(name="finish")
        generated >> consumed >> finished
