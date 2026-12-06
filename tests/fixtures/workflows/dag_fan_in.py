"""A diamond DAG: two branches depend on one task, and a final task depends on both branches.

top prints 2, left prints 3, right prints 4, and bottom prints 3+4.
"""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add
from fixtures.scripts import join

with Workflow(generate_name="dag-fan-in-", entrypoint="main") as workflow:
    with DAG(name="main"):
        top = add(name="top", arguments={"a": 1})
        left = add(name="left", arguments={"a": top.result})
        right = add(name="right", arguments={"a": top.result, "b": 2})
        bottom = join(name="bottom", arguments={"left": left.result, "right": right.result})
        top >> [left, right] >> bottom
