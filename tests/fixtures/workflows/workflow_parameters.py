"""A task argument refers to a workflow parameter with `{{workflow.parameters.start}}`.

With the default start of 1, first prints 2; run arguments can override start.
"""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="workflow-parameters-", entrypoint="main", arguments={"start": 1}) as workflow:
    with DAG(name="main"):
        add(name="first", arguments={"a": "{{workflow.parameters.start}}"})
