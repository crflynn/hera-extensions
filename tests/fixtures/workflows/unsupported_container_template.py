"""A DAG task that uses a Container template, which the runner does not support."""

from hera.workflows import DAG
from hera.workflows import Container
from hera.workflows import Workflow

with Workflow(generate_name="unsupported-container-template-", entrypoint="main") as workflow:
    echo = Container(name="echo", image="alpine", command=["echo", "hi"])
    with DAG(name="main"):
        echo(name="in-container")
