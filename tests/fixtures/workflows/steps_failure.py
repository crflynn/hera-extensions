"""A failed step lets the rest of its group finish, then later groups do not run.

bad fails, sibling in the same group succeeds, and later is omitted.
"""

from hera.workflows import Parallel
from hera.workflows import Steps
from hera.workflows import Workflow

from fixtures.scripts import add
from fixtures.scripts import fail

with Workflow(generate_name="steps-failure-", entrypoint="main") as workflow:
    with Steps(name="main"):
        with Parallel():
            fail(name="bad")
            add(name="sibling", arguments={"a": 1})
        add(name="later", arguments={"a": 1})
