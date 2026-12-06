"""A DAG template that calls itself.

Argo can stop recursion with `when`, which the runner does not support yet, so recursion would never end.
"""

from hera.workflows import DAG
from hera.workflows import Task
from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="unsupported-template-recursion-", entrypoint="main") as workflow:
    with DAG(name="loop"):
        step = add(name="step", arguments={"a": 1})
        again = Task(name="again", template="loop")
        step >> again
    with DAG(name="main"):
        Task(name="start", template="loop")
