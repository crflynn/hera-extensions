"""A DAG task calls another DAG template, once per call with its own inputs.

seed prints 2. double runs inner with x=2: inner.first prints 3 and inner.second prints 4.
again runs inner with x=10: first prints 11 and second prints 12.
Task names inside inner are scoped to each call, so the results are `double.first`, `again.first`, and so on.
"""

from hera.workflows import DAG
from hera.workflows import Parameter
from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="nested-dag-", entrypoint="main") as workflow:
    with DAG(name="inner", inputs=[Parameter(name="x")]) as inner:
        first = add(name="first", arguments={"a": "{{inputs.parameters.x}}"})
        second = add(name="second", arguments={"a": first.result})
        first >> second
    with DAG(name="main"):
        seed = add(name="seed", arguments={"a": 1})
        double = inner(name="double", arguments={"x": seed.result})
        again = inner(name="again", arguments={"x": 10})
        seed >> double
