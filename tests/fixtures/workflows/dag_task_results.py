"""DAG tasks pass `outputs.result` to later tasks.

first prints 2, second prints 2 + 10 = 12, and third prints 12 + 1 = 13.
"""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="dag-task-results-", entrypoint="main") as workflow:
    with DAG(name="main"):
        first = add(name="first", arguments={"a": 1})
        second = add(name="second", arguments={"a": first.result, "b": 10})
        third = add(name="third", arguments={"a": second.result})
        first >> second >> third
