"""Adapted from the Hera example pinned in the local runner adoption pilot.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/scripts/script_runner_io.py
"""

import json
from pathlib import Path
from typing import Annotated

from hera.workflows import Artifact
from hera.workflows import Parameter
from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script
from hera.workflows.io import Output
from pydantic import BaseModel


class MyObject(BaseModel):
    a_dict: dict[str, dict[str, str]]
    a_str: str = "a default string"


class MyOutput(Output):
    param_int: Annotated[int, Parameter(name="param-output")]


@script(constructor="runner", outputs=[Artifact(name="int-artifact", path="int-artifact.json")])
def writer() -> None:
    Path("int-artifact.json").write_text("100", encoding="utf-8")


@script(
    constructor="runner",
    inputs=[Artifact(name="artifact-input", path="input.json")],
    outputs=[Artifact(name="artifact-output", path="output.json")],
)
def pydantic_io(param_int: int, an_object: MyObject) -> MyOutput:
    artifact_int = json.loads(Path("input.json").read_text(encoding="utf-8"))
    Path("output.json").write_text(json.dumps(param_int), encoding="utf-8")
    print(json.dumps({"payload": an_object.model_dump(), "artifact_int": artifact_int}))
    return MyOutput(exit_code=1, result="Test!", param_int=42)


with Workflow(generate_name="pydantic-io-", entrypoint="use-pydantic-io") as workflow:
    with Steps(name="use-pydantic-io"):
        write_step = writer(name="writer")
        pydantic_io(
            name="pydantic-io",
            arguments=[
                write_step.get_artifact("int-artifact").with_name("artifact-input"),
                Parameter(name="param_int", value=101),
                Parameter(name="an_object", value='{"a_dict":{"my-new-key":{"nested":"value"}}}'),
            ],
        )
