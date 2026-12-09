"""Adapted from the Hera example pinned in the local runner adoption pilot.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/dags/dag_diamond_with_container.py
"""

from hera.workflows import DAG
from hera.workflows import Container
from hera.workflows import Parameter
from hera.workflows import Workflow

with Workflow(generate_name="dag-diamond-", entrypoint="diamond") as workflow:
    echo = Container(
        name="echo",
        image="busybox:1.37",
        command=["echo"],
        args=["{{inputs.parameters.message}}"],
        inputs=[Parameter(name="message")],
    )
    with DAG(name="diamond"):
        a = echo(name="A", arguments={"message": "A"})
        b = echo(name="B", arguments={"message": "B"})
        c = echo(name="C", arguments={"message": "C"})
        d = echo(name="D", arguments={"message": "D"})
        a >> [b, c] >> d
