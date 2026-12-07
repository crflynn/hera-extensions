"""Hera nested Steps example, adapted from its upstream example.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/steps/inner_steps.py
"""

from hera.workflows import Parameter
from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script


@script()
def label(name: str):
    print(f"task:{name}")


with Workflow(generate_name="hera-example-nested-steps-", entrypoint="calling-steps") as workflow:
    with Steps(name="inner", inputs=Parameter(name="call-label")) as inner:
        label(name="first", arguments={"name": f"first-{inner.get_parameter('call-label')}"})
        label(name="second", arguments={"name": f"second-{inner.get_parameter('call-label')}"})

    with Steps(name="calling-steps"):
        inner(name="call-one", arguments={"call-label": "one"})
        inner(name="call-two", arguments={"call-label": "two"})
