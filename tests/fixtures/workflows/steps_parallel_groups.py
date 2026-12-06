"""Steps run group by group; steps in a `Parallel` group can run at the same time.

one prints 2, then two prints 3 and three prints 4.
"""

from hera.workflows import Parallel
from hera.workflows import Steps
from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="steps-parallel-groups-", entrypoint="main") as workflow:
    with Steps(name="main"):
        one = add(name="one", arguments={"a": 1})
        with Parallel():
            add(name="two", arguments={"a": one.result})
            add(name="three", arguments={"a": one.result, "b": 2})
