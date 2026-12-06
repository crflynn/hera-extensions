"""Four independent DAG tasks that can run at the same time.

Each task records its start and end time in the `log_dir` workflow parameter so tests can measure overlap.
"""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import record

TASKS = ("p1", "p2", "p3", "p4")

with Workflow(generate_name="dag-parallel-tasks-", entrypoint="main", arguments={"log_dir": ""}) as workflow:
    with DAG(name="main"):
        for name in TASKS:
            record(name=name, arguments={"name": name, "log_dir": "{{workflow.parameters.log_dir}}"})
