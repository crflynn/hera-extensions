"""A Steps template calls another Steps template and a DAG template.

start prints 2. body runs the Steps template count with n=2, whose steps print 3 and then 4.
side runs the DAG template pair with an input default of 5, whose task prints 6.
finish runs after the group with body and side and prints 2.
"""

from hera.workflows import DAG
from hera.workflows import Parallel
from hera.workflows import Parameter
from hera.workflows import Steps
from hera.workflows import Workflow

from fixtures.scripts import add

with Workflow(generate_name="nested-steps-", entrypoint="main") as workflow:
    with Steps(name="count", inputs=[Parameter(name="n")]) as count:
        add(name="up", arguments={"a": "{{inputs.parameters.n}}"})
        add(name="again", arguments={"a": "{{steps.up.outputs.result}}"})
    with DAG(name="pair", inputs=[Parameter(name="value", default="5")]) as pair:
        add(name="only", arguments={"a": "{{inputs.parameters.value}}"})
    with Steps(name="main"):
        start = add(name="start", arguments={"a": 1})
        with Parallel():
            count(name="body", arguments={"n": start.result})
            pair(name="side")
        add(name="finish", arguments={"a": 1})
