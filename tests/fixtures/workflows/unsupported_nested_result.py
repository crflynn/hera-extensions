"""A task that reads `outputs.result` from a task that ran a DAG template.

Argo has no `outputs.result` for DAG and Steps templates; they need output parameters, which are Phase 3.
"""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="unsupported-nested-result-", entrypoint="main") as workflow:
    with DAG(name="inner") as inner:
        add(name="only", arguments={"a": 1})
    with DAG(name="main"):
        call = inner(name="call")
        use = add(name="use", arguments={"a": "{{tasks.call.outputs.result}}"})
        call >> use
