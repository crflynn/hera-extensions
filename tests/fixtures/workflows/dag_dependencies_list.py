"""A task declares its prerequisites with the `dependencies` list instead of `depends`.

combined runs after both inputs and prints 2+3.
"""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add
from fixtures.scripts import join

with Workflow(generate_name="dag-dependencies-list-", entrypoint="main") as workflow:
    with DAG(name="main"):
        left = add(name="left", arguments={"a": 1})
        right = add(name="right", arguments={"a": 2})
        join(
            name="combined",
            arguments={"left": left.result, "right": right.result},
            dependencies=["left", "right"],
        )
