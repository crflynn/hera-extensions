"""DAG fan-out status conditions adapted from Hera's pinned dynamic_fanout example.

The generated `with_param` value is replaced with literal arrays so the planner
can expand the tasks before execution.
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
    if value < 0:
        raise SystemExit(1)
    print(value)


@script()
def report(message: str):
    print(message)


with Workflow(generate_name="hera-dag-fanout-statuses-", entrypoint="d") as workflow:
    with DAG(name="d", fail_fast=False):
        generated = generate(name="generate")
        some_succeed = consume(name="some-succeed", arguments={"value": "{{item}}"}, with_param="[-1, 1]")
        all_fail = consume(name="all-fail", arguments={"value": "{{item}}"}, with_param="[-1, -2]")
        report(name="any-succeeded", arguments={"message": "any succeeded"}, depends="some-succeed.AnySucceeded")
        report(name="all-failed", arguments={"message": "all failed"}, depends="all-fail.AllFailed")
        generated >> [some_succeed, all_fail]
