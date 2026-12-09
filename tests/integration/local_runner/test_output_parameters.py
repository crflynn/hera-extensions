"""Named Script outputs are passed as parameter text, independently of stdout and artifacts."""

import json
import os
from typing import cast

import pytest
from fixtures.runner_scripts import describe
from fixtures.runner_scripts import named_report
from fixtures.runner_scripts import named_values
from hera.workflows import DAG
from hera.workflows import Parameter
from hera.workflows import Steps
from hera.workflows import Task
from hera.workflows import Workflow

from hera_extensions.local_runner import ArtifactLimits
from hera_extensions.local_runner import Phase
from hera_extensions.local_runner import UnsupportedWorkflowError
from hera_extensions.local_runner import run


@pytest.mark.parametrize("executor", ["subprocess", "in-process"])
@pytest.mark.parametrize("graph", ["dag", "steps"])
def test_hera_typed_outputs_reach_a_typed_consumer(executor, graph, tmp_path, monkeypatch):
    inherited = tmp_path / "inherited-directory"
    monkeypatch.setenv("hera__outputs_directory", str(inherited))
    with Workflow(generate_name="named-outputs-", entrypoint="main") as workflow:
        with DAG(name="main") if graph == "dag" else Steps(name="main"):
            emit = named_values if graph == "dag" else named_report
            producer = emit(name="produce", arguments={"a": 3})
            consumer = describe(
                name="consume", arguments=[Parameter(name="label", value="sum"), producer.get_parameter("values")]
            )
            if graph == "dag":
                cast(Task, producer) >> cast(Task, consumer)

    result = run(workflow, executor=executor, workdir=tmp_path)

    assert result.succeeded, result.failed_tasks
    producer_result = result.tasks["produce"]
    assert producer_result.output_parameters == (
        {"values": "[3, 6]"} if graph == "dag" else {"values": "[3, 6]", "ready": "true"}
    )
    assert producer_result.result == ("" if graph == "dag" else "report")
    assert json.loads(result.tasks["consume"].result or "") == {"label": "sum", "total": 9}
    assert not inherited.exists()
    assert os.environ["hera__outputs_directory"] == str(inherited)


def inline_workflow():
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {"name": "inline-output-parameters"},
        "spec": {
            "entrypoint": "main",
            "templates": [
                {
                    "name": "main",
                    "dag": {
                        "tasks": [
                            {"name": "produce", "template": "writer"},
                            {
                                "name": "consume",
                                "template": "reader",
                                "depends": "produce",
                                "arguments": {
                                    "parameters": [
                                        {"name": "count", "value": "{{tasks.produce.outputs.parameters.count}}"}
                                    ]
                                },
                            },
                        ]
                    },
                },
                {
                    "name": "writer",
                    "script": {
                        "image": "python:3.12",
                        "source": "from pathlib import Path\n"
                        "Path('count').write_bytes(b'  7\\n')\n"
                        "Path('note').write_bytes(' café\\r\\n\\n'.encode('utf-8'))\n"
                        "print('stdout')\n",
                    },
                    "outputs": {
                        "parameters": [
                            {"name": "count", "valueFrom": {"path": "count"}},
                            {"name": "note", "valueFrom": {"path": "note"}},
                        ]
                    },
                },
                {
                    "name": "reader",
                    "inputs": {"parameters": [{"name": "count"}]},
                    "script": {"image": "python:3.12", "source": "print(int({{inputs.parameters.count}}) + 1)"},
                },
            ],
        },
    }


def test_inline_parameters_preserve_text_except_one_trailing_newline():
    result = run(inline_workflow())

    assert result.succeeded, result.failed_tasks
    assert result.tasks["produce"].output_parameters == {"count": "  7", "note": " café\r\n"}
    assert result.tasks["produce"].result == "stdout"
    assert result.tasks["consume"].result == "8"


def test_compact_nested_json_is_passed_as_literal_parameter_text():
    manifest = inline_workflow()
    main, _, reader = manifest["spec"]["templates"]
    payload = '{"outer":{"inner":1}}'
    main["dag"]["tasks"][1]["arguments"]["parameters"].append({"name": "payload", "value": payload})
    reader["inputs"]["parameters"].append({"name": "payload"})
    reader["script"]["source"] += "\nprint('{{inputs.parameters.payload}}')"

    result = run(manifest)

    assert result.succeeded, result.failed_tasks
    assert result.tasks["consume"].result == f"8\n{payload}"


@pytest.mark.parametrize(
    ("action", "reason"),
    [
        ("Path('note').unlink()", "missing"),
        ("Path('note').unlink(); Path('note').symlink_to('count')", "symlink"),
        ("Path('note').write_bytes(b'\\xff')", "UTF-8"),
        ("Path('note').write_bytes(b'a' * (256 * 1024 + 1))", "limit"),
        (None, "missing-artifact"),
    ],
)
def test_collection_error_exposes_no_outputs_and_consumer_does_not_start(action, reason, tmp_path):
    manifest = inline_workflow()
    main, producer, _ = manifest["spec"]["templates"]
    producer["outputs"]["artifacts"] = [{"name": "file", "path": "file"}]
    if action is not None:
        producer["script"]["source"] += f"Path('file').touch()\n{action}\n"
    main["dag"]["tasks"][1]["depends"] = "produce.Errored"

    limits = ArtifactLimits(max_artifacts=1, max_artifact_bytes=10, max_total_bytes=10)
    result = run(manifest, executor="in-process", artifact_limits=limits, workdir=tmp_path)

    source = result.tasks["produce"]
    assert source.phase is Phase.ERROR and source.exit_code == 0
    assert source.message is not None
    assert ("output artifact 'file'" if action is None else reason) in source.message
    assert not source.output_parameters and not source.output_artifacts
    assert result.tasks["consume"].phase is Phase.ERROR
    assert result.tasks["consume"].exit_code is None
    assert result.run_dir is not None
    assert not (result.run_dir / "consume").exists()
    assert not list((result.run_dir / ".artifacts").rglob("*"))


def test_retry_does_not_reuse_an_earlier_attempts_parameter(tmp_path):
    manifest = inline_workflow()
    writer = manifest["spec"]["templates"][1]
    manifest["spec"]["entrypoint"] = "writer"
    writer["outputs"]["parameters"].pop()
    writer["retryStrategy"] = {"limit": 1}
    writer["script"]["source"] = (
        "from pathlib import Path\n"
        "if not Path('started').exists():\n"
        "    Path('started').touch()\n"
        "    Path('count').write_text('stale')\n"
        "    raise SystemExit(1)\n"
        "print('retry')\n"
    )

    result = run(manifest, executor="in-process", workdir=tmp_path)

    task = result.tasks["writer"]
    assert task.phase is Phase.ERROR and task.exit_code == 0
    assert task.stdout == "retry\n"
    assert not task.output_parameters
    assert result.run_dir is not None and not (result.run_dir / "writer/count").exists()


@pytest.mark.parametrize("change", ["unknown", "not-ancestor", "wrong-prefix", "absolute", "overlap", "expression"])
def test_invalid_parameter_declarations_or_bindings_fail_preflight(change, tmp_path):
    manifest = inline_workflow()
    main, writer, _ = manifest["spec"]["templates"]
    consume = main["dag"]["tasks"][1]
    argument = consume["arguments"]["parameters"][0]
    if change == "unknown":
        argument["value"] = "{{tasks.produce.outputs.parameters.missing}}"
    elif change == "not-ancestor":
        del consume["depends"]
    elif change == "wrong-prefix":
        argument["value"] = "{{steps.produce.outputs.parameters.count}}"
    elif change == "absolute":
        writer["outputs"]["parameters"][0]["valueFrom"]["path"] = "/tmp/global"
    elif change == "overlap":
        writer["outputs"]["artifacts"] = [{"name": "file", "path": "count"}]
    else:
        argument["value"] = "{{=tasks.produce.outputs.parameters.count}}"

    with pytest.raises(UnsupportedWorkflowError) as caught:
        run(manifest, workdir=tmp_path)

    assert any("parameters" in issue.location or "artifacts" in issue.location for issue in caught.value.issues)
    assert not list(tmp_path.iterdir())
