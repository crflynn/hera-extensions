"""A DAG with `failFast: false` keeps starting independent tasks after a failure.

broken and independent have no dependencies.
With one task at a time, broken runs first because tasks start in name order.
independent still runs, and the workflow fails because broken failed.
With the default `failFast: true`, independent would be omitted.
"""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add
from fixtures.scripts import fail

with Workflow(generate_name="dag-fail-fast-disabled-", entrypoint="main") as workflow:
    with DAG(name="main", fail_fast=False):
        fail(name="broken")
        add(name="independent", arguments={"a": 1})
