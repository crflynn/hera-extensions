"""The entrypoint is a Script template; its inputs come from workflow parameters of the same name.

The workflow sets a to 41, so the add task prints 42.
"""

from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="script-entrypoint-", entrypoint="add", arguments={"a": 41}) as workflow:
    add()
