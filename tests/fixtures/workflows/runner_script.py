"""A DAG of Hera runner-constructor scripts.

`first` doubles 3 and prints 6. `second` doubles that result and prints 12.
`summary` receives a JSON list and prints {"label": "sum", "total": 18}.
"""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.runner_scripts import describe
from fixtures.runner_scripts import double

with Workflow(generate_name="runner-script-", entrypoint="main") as workflow:
    with DAG(name="main"):
        first = double(name="first", arguments={"a": 3})
        second = double(name="second", arguments={"a": first.result})
        summary = describe(name="summary", arguments={"label": "sum", "values": "[6, 12]"})
        first >> second
