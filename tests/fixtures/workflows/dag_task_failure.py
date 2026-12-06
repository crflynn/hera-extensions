"""A failed task fails the workflow, and tasks that depend on it do not run.

ok succeeds, broken exits with code 3 and writes "boom" to stderr, and after is omitted.
"""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add
from fixtures.scripts import fail

with Workflow(generate_name="dag-task-failure-", entrypoint="main") as workflow:
    with DAG(name="main"):
        ok = add(name="ok", arguments={"a": 1})
        broken = fail(name="broken")
        after = add(name="after", arguments={"a": 1})
        ok >> broken >> after
