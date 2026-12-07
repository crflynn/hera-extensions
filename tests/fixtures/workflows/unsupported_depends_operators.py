"""A `depends` expression that negates a compound condition, outside the supported subset."""

from hera.workflows import DAG
from hera.workflows import Workflow

from fixtures.scripts import add
from fixtures.scripts import fail

with Workflow(generate_name="unsupported-depends-operators-", entrypoint="main") as workflow:
    with DAG(name="main"):
        fail(name="broken")
        add(name="ok", arguments={"a": 1})
        add(name="after", arguments={"a": 1}, depends="!(broken.Failed || ok.Succeeded)")
