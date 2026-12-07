"""A Script-based adaptation of Hera's pinned exit_handlers example.

The Steps exit handler branches on `workflow.status`. Container tasks and other
workflow variables from the upstream example are outside this fixture.
Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/upstream/exit_handlers.py
"""

from hera.workflows import DAG
from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script


@script()
def intentional_fail():
    raise SystemExit(1)


@script()
def succeed():
    print("done")


@script()
def notify():
    print("cleanup")


@script()
def celebrate():
    print("hooray")


@script()
def cry():
    print("boohoo")


with Workflow(
    generate_name="hera-exit-handler-",
    entrypoint="main-fail",
    on_exit="exit-handler",
) as workflow:
    with DAG(name="main-fail"):
        intentional_fail(name="fail")
    with DAG(name="main-success"):
        succeed(name="succeed")
    with Steps(name="exit-handler"):
        notify(name="notify")
        celebrate(name="celebrate", when="{{workflow.status}} == Succeeded")
        cry(name="cry", when="{{workflow.status}} != Succeeded")
