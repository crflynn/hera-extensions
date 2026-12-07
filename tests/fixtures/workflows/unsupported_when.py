"""A `when` condition that uses the unsupported `workflow.name` variable."""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="unsupported-when-", entrypoint="main") as workflow:
    with DAG(name="main"):
        add(name="conditional", arguments={"a": 1}, when="{{workflow.name}} == x")
