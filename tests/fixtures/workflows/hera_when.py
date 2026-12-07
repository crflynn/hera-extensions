"""A deterministic conditional branch on a preceding task's result."""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script


@script()
def choose():
    print("heads")


@script()
def heads_branch():
    print("heads branch")


@script()
def tails_branch():
    print("tails branch")


with Workflow(generate_name="when-branch-", entrypoint="main") as workflow:
    with DAG(name="branch") as branch:
        flip = choose(name="flip")
        heads = heads_branch(name="heads", when="{{tasks.flip.outputs.result}} == heads")
        tails = tails_branch(name="tails", when="{{tasks.flip.outputs.result}} == tails")
        flip >> [heads, tails]
        after_tails = heads_branch(name="after-tails")
        tails >> after_tails
    with DAG(name="main"):
        branch(name="choose")
