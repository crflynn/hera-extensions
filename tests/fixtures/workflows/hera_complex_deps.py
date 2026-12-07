"""Deterministic variant of Hera's pinned example: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/dags/complex_deps.py."""

from hera.workflows import DAG
from hera.workflows import Workflow
from hera.workflows import script


@script()
def foo(p):
    if p < 0.5:
        raise ValueError(p)
    print(42)


with Workflow(generate_name="complex-deps-", entrypoint="d") as workflow:
    with DAG(name="d"):
        a = foo(name="a", arguments={"p": 0.6})
        b = foo(name="b", arguments={"p": 0.3})
        c = foo(name="c", arguments={"p": 0.7})
        d = foo(name="d", arguments={"p": 0.9})
        foo(
            name="after-failed-not-succeeded",
            arguments={"p": 0.8},
            depends="b.Failed && !b.Succeeded",
        )
        foo(name="after-not-failed", arguments={"p": 0.8}, depends="!b.Failed")
        foo(name="after-errored", arguments={"p": 0.8}, depends="b.Errored")

        a >> [b, c]
        [a, (b | c)] >> d
