"""DAG exit-handler conditions adapted from Argo's exit-handlers example.

This adaptation exercises workflow.status in entrypoint and onExit conditions, task arguments, and script source.
Source: https://argo-workflows.readthedocs.io/en/latest/walk-through/exit-handlers/
"""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script


@script()
def intentional_fail():
    raise SystemExit(1)


@script()
def notify(status: str):
    print(status, "{{workflow.status}}")


@script()
def celebrate():
    print("hooray")


@script()
def cry():
    print("boohoo")


with Workflow(
    generate_name="argo-exit-handler-dag-",
    entrypoint="main-fail",
    on_exit="exit-handler",
) as workflow:
    with DAG(name="main-fail"):
        intentional_fail(name="fail", when="{{workflow.status}} == Running")
    with DAG(name="exit-handler"):
        notify(name="notify", arguments={"status": "{{workflow.status}}"})
        celebrate(name="celebrate", when="{{workflow.status}} == Succeeded")
        cry(name="cry", when="{{workflow.status}} == Failed")
