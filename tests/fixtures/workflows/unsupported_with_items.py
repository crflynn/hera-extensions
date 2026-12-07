"""A DAG task that combines the mutually exclusive `withItems` and `withParam` fields."""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="unsupported-with-items-", entrypoint="main") as workflow:
    with DAG(name="main"):
        add(name="looped", arguments={"a": "{{item}}"}, with_items=[1, 2], with_param="[3]")
