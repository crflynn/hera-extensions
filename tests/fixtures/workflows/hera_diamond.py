"""Hera Script-backed DAG diamond, adapted from its upstream example.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/dags/dag_diamond_with_script.py
"""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script


@script(image="python:3.12")
def echo(label):
    print(f"task:{label}")


with Workflow(generate_name="hera-example-diamond-", entrypoint="main") as workflow:
    with DAG(name="main"):
        start = echo(name="start", arguments={"label": "start"})
        left = echo(name="left", arguments={"label": "left"})
        right = echo(name="right", arguments={"label": "right"})
        finish = echo(name="finish", arguments={"label": "finish"})
        start >> [left, right] >> finish
