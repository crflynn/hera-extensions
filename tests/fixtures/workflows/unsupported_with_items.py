"""A DAG task with `withItems`, which is outside the supported Steps-only subset."""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="unsupported-with-items-", entrypoint="main") as workflow:
    with DAG(name="main"):
        add(name="looped", arguments={"a": "{{item}}"}, with_items=[1, 2])
