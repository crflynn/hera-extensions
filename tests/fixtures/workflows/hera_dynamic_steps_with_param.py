"""Dynamic Steps `withParam` adapted from Hera's pinned JSON payload fan-out example.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/json_payload_fanout.py
"""

from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script


@script()
def generate():
    import json

    print(json.dumps([{"message": "hello"}, {"message": "world"}]))


@script()
def consume(message: str):
    print(message)


@script()
def finish():
    print("done")


with Workflow(generate_name="hera-dynamic-steps-with-param-", entrypoint="s") as workflow:
    with Steps(name="s"):
        generated = generate(name="generate")
        consume(
            name="consume",
            arguments={"message": "{{item.message}}"},
            with_param=generated.result,
        )
        finish(name="finish")
