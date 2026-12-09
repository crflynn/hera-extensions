"""Host execution of workflows adapted from the published adoption pilot."""

import json

import pytest
from fixtures.workflows import hera_pilot_conditional_dag
from fixtures.workflows import hera_pilot_typed_io

from hera_extensions.local_runner import ArtifactLimits
from hera_extensions.local_runner import Phase
from hera_extensions.local_runner import run


@pytest.mark.parametrize(("selected", "skipped"), [("heads", "tails"), ("tails", "heads")])
def test_pilot_conditional_dag_reports_the_selected_leaf(selected, skipped):
    result = run(hera_pilot_conditional_dag.workflow, arguments={"side": selected})

    assert result.succeeded, result.failed_tasks
    assert result.tasks[selected].phase is Phase.SUCCEEDED
    assert result.tasks[selected].result == selected
    assert result.tasks[skipped].phase is Phase.SKIPPED


def test_pilot_typed_io_validates_payload_and_preserves_intended_failure(tmp_path):
    result = run(
        hera_pilot_typed_io.workflow,
        artifact_limits=ArtifactLimits(max_artifacts=4, max_artifact_bytes=64, max_total_bytes=256),
        workdir=tmp_path,
    )

    assert result.tasks["writer"].phase is Phase.SUCCEEDED
    assert result.phase is Phase.FAILED
    consumer = result.tasks["pydantic-io"]
    assert consumer.phase is Phase.FAILED
    assert consumer.exit_code == 1
    payload, message = consumer.stdout.splitlines()
    assert json.loads(payload) == {
        "payload": {"a_dict": {"my-new-key": {"nested": "value"}}, "a_str": "a default string"},
        "artifact_int": 100,
    }
    assert message == "Test!"
    assert result.run_dir is not None
    task_dir = result.run_dir / "pydantic-io"
    assert (task_dir / ".hera-outputs/parameters/param-output").read_text(encoding="utf-8") == "42"
    assert (task_dir / "output.json").read_text(encoding="utf-8") == "101"
    assert not consumer.output_parameters and not consumer.output_artifacts
