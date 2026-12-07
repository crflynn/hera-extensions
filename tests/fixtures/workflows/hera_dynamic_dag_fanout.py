"""Dynamic DAG `withParam` adapted from Hera's pinned JSON payload fan-out example.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/json_payload_fanout.py
"""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script


@script()
def generate():
    import json

    print(json.dumps([{"message": "hello"}, {"message": "world"}, {"message": "fail"}]))


@script()
def generate_all_fail():
    import json

    print(json.dumps([{"message": "fail-one"}, {"message": "fail-two"}]))


@script()
def consume(message: str):
    if message.startswith("fail"):
        raise SystemExit(1)
    print(message)


@script()
def report(message: str):
    print(message)


with Workflow(generate_name="hera-dynamic-dag-fanout-", entrypoint="d") as workflow:
    with DAG(name="d", fail_fast=False):
        generated = generate(name="generate")
        consumed = consume(name="consume", arguments={"message": "{{item.message}}"}, with_param=generated.result)
        all_failed_generated = generate_all_fail(name="generate-all-fail")
        conditional = consume(
            name="conditional",
            arguments={"message": "{{item.message}}"},
            with_param=generated.result,
            when="{{item.message}} == hello",
        )
        all_failed = consume(
            name="all-fail", arguments={"message": "{{item.message}}"}, with_param=all_failed_generated.result
        )
        report(name="after-any-succeeded", arguments={"message": "any succeeded"}, depends="consume.AnySucceeded")
        report(name="after-mixed-all-failed", arguments={"message": "all failed"}, depends="consume.AllFailed")
        report(name="after-all-failed", arguments={"message": "all failed"}, depends="all-fail.AllFailed")
        report(
            name="after-conditional-succeeded",
            arguments={"message": "conditional succeeded"},
            depends="conditional.Succeeded",
        )
        generated >> [consumed, conditional]
        all_failed_generated >> all_failed
