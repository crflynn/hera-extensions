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
        failed_items = consume(name="failed-items", arguments={"value": "{{item}}"}, with_param="[-1, 1]")
        errored_items = consume(name="errored-items", arguments={"value": "{{item}}"}, with_param="[0, 1]")
        mixed_items = consume(name="mixed-items", arguments={"value": "{{item}}"}, with_param="[-1, 0]")
        skipped_items = consume(
            name="skipped-items",
            arguments={"value": "{{item}}"},
            with_param="[1, 2]",
            when="{{tasks.generate.outputs.result}} == never",
        )
        report(name="any-succeeded", arguments={"message": "any succeeded"}, depends="some-succeed.AnySucceeded")
        report(name="all-failed", arguments={"message": "all failed"}, depends="all-fail.AllFailed")
        report(name="failed", arguments={"message": "failed"}, depends="failed-items.Failed")
        report(name="errored", arguments={"message": "errored"}, depends="errored-items.Errored")
        report(name="mixed-errored", arguments={"message": "mixed errored"}, depends="mixed-items.Errored")
        report(name="mixed-failed", arguments={"message": "mixed failed"}, depends="mixed-items.Failed")
        report(name="skipped-succeeded", arguments={"message": "skipped succeeded"}, depends="skipped-items.Succeeded")
        report(name="skipped-status", arguments={"message": "skipped status"}, depends="skipped-items.Skipped")
        report(name="omitted-status", arguments={"message": "omitted status"}, depends="skipped-items.Omitted")
        generated >> [some_succeed, all_fail, failed_items, errored_items, mixed_items, skipped_items]
