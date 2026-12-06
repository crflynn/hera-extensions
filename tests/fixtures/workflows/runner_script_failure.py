"""A Hera runner-constructor script that raises, so its task fails and the workflow fails."""

from hera.workflows import Steps
from hera.workflows import Workflow

from fixtures.runner_scripts import fail_loudly

with Workflow(generate_name="runner-script-failure-", entrypoint="main") as workflow:
    with Steps(name="main"):
        fail_loudly(name="raise")
