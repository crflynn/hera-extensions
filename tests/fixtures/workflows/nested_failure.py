"""A failure inside a nested DAG fails the task that called it, and each DAG applies its own failFast.

inner has failFast off: broken fails, after depends on it and is omitted, and sibling still runs and prints 2.
call, the task that ran inner, then fails. main has failFast on, and later depends on call, so it is omitted.
"""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add
from fixtures.scripts import fail

with Workflow(generate_name="nested-failure-", entrypoint="main") as workflow:
    with DAG(name="inner", fail_fast=False) as inner:
        broken = fail(name="broken")
        after = add(name="after", arguments={"a": 1})
        add(name="sibling", arguments={"a": 1})
        broken >> after
    with DAG(name="main"):
        call = inner(name="call")
        later = add(name="later", arguments={"a": 1})
        call >> later
