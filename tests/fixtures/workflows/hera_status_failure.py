"""Deterministic failure variant of Hera's pinned status example: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/dags/conditional_on_task_status.py."""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script


@script()
def random():
    raise RuntimeError("expected failure")


@script()
def success():
    print("success handler")


@script()
def failure():
    print("failure handler")


with Workflow(generate_name="conditional-status-failure-", entrypoint="d") as workflow:
    with DAG(name="d"):
        task = random()
        assert task is not None
        task.on_success(success())
        task.on_failure(failure())
