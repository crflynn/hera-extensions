"""A task with a `when` condition, which the runner does not support yet."""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="unsupported-when-", entrypoint="main") as workflow:
    with DAG(name="main"):
        add(name="conditional", arguments={"a": 1}, when="{{workflow.name}} == x")
