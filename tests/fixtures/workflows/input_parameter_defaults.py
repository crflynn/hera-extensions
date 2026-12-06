"""A task that omits an input with a default gets the default value.

add declares b with a default of 1; the task passes only a, so it prints 6.
"""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="input-parameter-defaults-", entrypoint="main") as workflow:
    with DAG(name="main"):
        add(name="defaulted", arguments={"a": 5})
