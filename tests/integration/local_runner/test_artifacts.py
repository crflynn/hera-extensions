"""Local artifact handoff with real Python tasks and no artifact repository."""

from pathlib import Path

import pytest
from hera.workflows import Workflow

from hera_extensions.local_runner import ArtifactLimits
from hera_extensions.local_runner import Phase
from hera_extensions.local_runner import UnsupportedWorkflowError
from hera_extensions.local_runner import run
from hera_extensions.local_runner import validate

LIMITS = ArtifactLimits(max_artifacts=12, max_artifact_bytes=100, max_total_bytes=1000)


def script(name, source, *, inputs=(), outputs=()):
    template = {"name": name, "script": {"image": "python:3.12", "command": ["python"], "source": source}}
    for section, artifacts in (("inputs", inputs), ("outputs", outputs)):
        if artifacts:
            template[section] = {"artifacts": [{"name": name, "path": path} for name, path in artifacts]}
    return template


def binding(name, *, prefix="tasks", output=None):
    return {"name": name, "from": f"{{{{{prefix}.build.outputs.artifacts.{output or name}}}}}"}


def workflow(kind="dag"):
    prefix = "tasks" if kind == "dag" else "steps"
    producer = script(
        "produce",
        "from pathlib import Path\n"
        "Path('data/empty').mkdir(parents=True)\n"
        "Path('data/literal').write_bytes(b'\\xff\\x00')\n"
        "Path('report').write_text('ok')\n"
        "print(Path.cwd())\n",
        outputs=[("report", "report"), ("data", "data")],
    )
    consumer = script(
        "consume",
        "from pathlib import Path\n"
        "assert Path('in/data/empty').is_dir()\n"
        "assert Path('in/data/literal').read_bytes() == b'\\xff\\x00'\n"
        "report = Path('in/report')\n"
        "print(report.read_text())\n"
        "report.write_text('edited locally')\n",
        inputs=[("report", "in/report"), ("data", "in/data")],
    )
    build = {"name": "build", "template": "produce"}
    consumers = [
        {
            "name": name,
            "template": "consume",
            "arguments": {"artifacts": [binding(artifact, prefix=prefix) for artifact in ("report", "data")]},
        }
        for name in ("edit", "read")
    ]
    if kind == "dag":
        consumers[0]["depends"] = "build"
        consumers[1]["depends"] = "edit"
        root = {"name": "main", "dag": {"tasks": [build, *consumers]}}
    else:
        root = {"name": "main", "steps": [[build], consumers]}
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {"name": "local-artifacts"},
        "spec": {"entrypoint": "main", "templates": [root, producer, consumer]},
    }


@pytest.mark.parametrize(("kind", "executor"), [("dag", "subprocess"), ("steps", "in-process")])
def test_handoff_preserves_bytes_and_gives_each_consumer_a_private_copy(kind, executor, tmp_path):
    manifest = workflow(kind)
    source = Workflow.from_dict(manifest) if kind == "steps" else manifest

    result = run(source, executor=executor, artifact_limits=LIMITS, workdir=tmp_path)

    assert result.succeeded, result.failed_tasks
    assert [result.tasks[name].result for name in ("edit", "read")] == ["ok", "ok"]
    report, data = result.tasks["build"].output_artifacts
    assert (report.name, report.relative_path, report.kind, report.size_bytes) == ("report", "report", "file", 2)
    assert report.path is not None and report.path.read_text() == "ok"
    assert data.path is not None and (data.path / "literal").read_bytes() == b"\xff\x00"
    assert data.kind == "directory" and data.size_bytes == 2
    assert result.run_dir is not None
    assert (result.run_dir / "edit/in/report").read_text() == "edited locally"


@pytest.mark.parametrize("producer_fails", [False, True])
def test_temporary_artifacts_are_deleted_after_success_and_failure(producer_fails):
    manifest = workflow()
    if producer_fails:
        manifest["spec"]["templates"][1]["script"]["source"] += "raise SystemExit(1)\n"

    result = run(manifest, executor="in-process", artifact_limits=LIMITS)

    build = result.tasks["build"]
    assert result.succeeded is not producer_fails, result.failed_tasks
    assert not Path(build.stdout.strip()).parent.exists()
    if producer_fails:
        assert not build.output_artifacts
        assert result.tasks["edit"].phase is Phase.OMITTED
    else:
        assert result.tasks["read"].result == "ok"
        assert len(build.output_artifacts) == 2
        assert all(artifact.path is None for artifact in build.output_artifacts)


def test_artifact_bindings_are_scoped_to_a_nested_graph_invocation(tmp_path):
    manifest = workflow()
    spec = manifest["spec"]
    inner, producer, _ = spec["templates"]
    inner["name"] = "inner"
    inner["inputs"] = {"parameters": [{"name": "token"}]}
    inner["dag"]["tasks"][0]["arguments"] = {"parameters": [{"name": "token", "value": "{{inputs.parameters.token}}"}]}
    producer["inputs"] = {"parameters": [{"name": "token"}]}
    producer["script"]["source"] = producer["script"]["source"].replace("'ok'", "'{{inputs.parameters.token}}'")
    spec["templates"].append(
        {
            "name": "main",
            "dag": {
                "tasks": [
                    {
                        "name": name,
                        "template": "inner",
                        "arguments": {"parameters": [{"name": "token", "value": name}]},
                    }
                    for name in ("left", "right")
                ]
            },
        }
    )

    result = run(manifest, artifact_limits=LIMITS, workdir=tmp_path)

    assert result.succeeded, result.failed_tasks
    for name in ("left", "right"):
        assert result.tasks[f"{name}.read"].result == name
        snapshot = result.tasks[f"{name}.build"].output_artifacts[0].path
        assert snapshot is not None and snapshot.read_text() == name


@pytest.mark.parametrize(
    "path", ["/etc/data", "a/../report", "SCRIPT.py/subdir", "{{inputs.parameters.path}}", "data/a"]
)
def test_unsafe_or_overlapping_paths_fail_preflight(path, tmp_path):
    manifest = workflow()
    manifest["spec"]["templates"][1]["outputs"]["artifacts"][0]["path"] = path

    with pytest.raises(UnsupportedWorkflowError) as caught:
        run(manifest, artifact_limits=LIMITS, workdir=tmp_path)

    assert any("spec.templates[produce].outputs.artifacts" in issue.location for issue in caught.value.issues)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("change", ["wrong-scope", "missing-output", "not-ancestor", "fanout", "remote-field"])
def test_unsupported_artifact_bindings_fail_preflight(change, tmp_path):
    manifest = workflow()
    main, produce, _ = manifest["spec"]["templates"]
    build, edit, _ = main["dag"]["tasks"]
    if change == "wrong-scope":
        edit["arguments"]["artifacts"][0] = binding("report", prefix="steps")
    elif change == "missing-output":
        edit["arguments"]["artifacts"][0] = binding("report", output="missing")
    elif change == "not-ancestor":
        del edit["depends"]
    elif change == "fanout":
        build["withItems"] = ["one", "two"]
    else:
        produce["outputs"]["artifacts"][0]["s3"] = {"key": "not-a-local-file"}

    assert any("artifact" in issue.location.lower() or "artifact" in str(issue).lower() for issue in validate(manifest))
    with pytest.raises(UnsupportedWorkflowError):
        run(manifest, artifact_limits=LIMITS, workdir=tmp_path)
    assert not list(tmp_path.iterdir())


def test_limits_are_required_before_an_artifact_run_creates_its_workspace(tmp_path):
    with pytest.raises(ValueError, match="artifact_limits"):
        run(workflow(), workdir=tmp_path)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("source", "max_artifact_bytes"),
    [
        ("pass", 100),
        ("Path('data').symlink_to('report')", 100),
        ("Path('data').mkdir()\nPath('data/link').symlink_to('../report')", 100),
        ("Path('data').write_text('larger than the per-artifact limit')", 2),
    ],
)
def test_publication_failure_does_not_expose_any_output(source, max_artifact_bytes, tmp_path):
    manifest = workflow()
    main, producer, _ = manifest["spec"]["templates"]
    producer["script"]["source"] = f"from pathlib import Path\nPath('report').write_text('ok')\n{source}\n"
    main["dag"]["tasks"][1]["depends"] = "build.Errored"

    limits = ArtifactLimits(max_artifacts=12, max_artifact_bytes=max_artifact_bytes, max_total_bytes=1000)
    result = run(manifest, executor="in-process", artifact_limits=limits, workdir=tmp_path)

    build = result.tasks["build"]
    assert build.phase is Phase.ERROR and build.exit_code == 0
    assert build.message is not None and "data" in build.message
    assert not build.output_artifacts
    assert result.tasks["edit"].phase is Phase.ERROR
    assert result.tasks["edit"].exit_code is None
    assert result.run_dir is not None
    assert not (result.run_dir / "edit").exists()
    assert not list((result.run_dir / ".artifacts").rglob("*"))


@pytest.mark.parametrize(("policy", "retry"), [("OnError", True), ("Always", True), ("OnFailure", False)])
@pytest.mark.parametrize("missing", ["parameter", "artifact"])
def test_output_collection_error_obeys_retry_policy(policy, retry, missing, tmp_path):
    manifest = workflow()
    producer = manifest["spec"]["templates"][1]
    manifest["spec"]["entrypoint"] = "produce"
    producer["retryStrategy"] = {"limit": 1, "retryPolicy": policy}
    producer["outputs"]["parameters"] = [{"name": "count", "valueFrom": {"path": "count"}}]
    first_output = "Path('data').write_text('old')" if missing == "parameter" else "Path('count').write_text('1')"
    producer["script"]["source"] = (
        "from pathlib import Path\n"
        "if not Path('attempted').exists():\n"
        "    Path('attempted').touch()\n"
        "    Path('report').write_text('old')\n"
        f"    {first_output}\n"
        "    print('first attempt')\n"
        "    raise SystemExit(0)\n"
        "Path('report').write_text('new')\n"
        "Path('data').write_text('fresh')\n"
        "Path('count').write_text('2')\n"
        "print('second attempt')\n"
    )
    limits = ArtifactLimits(max_artifacts=2, max_artifact_bytes=5, max_total_bytes=8)

    result = run(manifest, executor="in-process", artifact_limits=limits, workdir=tmp_path)

    task = result.tasks["produce"]
    assert result.run_dir is not None
    assert task.exit_code == 0
    if retry:
        assert task.phase is Phase.SUCCEEDED and task.stdout == "second attempt\n"
        assert task.output_parameters == {"count": "2"}
        contents = {}
        for artifact in task.output_artifacts:
            assert artifact.path is not None
            contents[artifact.name] = artifact.path.read_text()
        assert contents == {"report": "new", "data": "fresh"}
    else:
        assert task.phase is Phase.ERROR and task.stdout == "first attempt\n"
        assert not task.output_parameters and not task.output_artifacts
        assert not list((result.run_dir / ".artifacts").rglob("*"))


def test_retry_does_not_publish_an_earlier_attempts_output(tmp_path):
    manifest = workflow()
    producer = manifest["spec"]["templates"][1]
    producer["outputs"]["artifacts"].pop()
    manifest["spec"]["entrypoint"] = "produce"
    producer["retryStrategy"] = {"limit": 1}
    producer["script"]["source"] = (
        "from pathlib import Path\n"
        "if not Path('attempted').exists():\n"
        "    Path('attempted').touch()\n"
        "    Path('report').write_text('stale')\n"
        "    raise SystemExit(1)\n"
        "print('second attempt')\n"
    )

    result = run(manifest, executor="in-process", artifact_limits=LIMITS, workdir=tmp_path)

    task = result.tasks["produce"]
    assert task.phase is Phase.ERROR and task.exit_code == 0
    assert task.stdout == "second attempt\n"
    assert not task.output_artifacts
    assert result.run_dir is not None
    assert (result.run_dir / "produce/attempted").exists()
    assert not (result.run_dir / "produce/report").exists()


@pytest.mark.parametrize(
    "limits",
    [
        ArtifactLimits(max_artifacts=3, max_artifact_bytes=100, max_total_bytes=1000),
        ArtifactLimits(max_artifacts=12, max_artifact_bytes=100, max_total_bytes=6),
    ],
)
def test_copy_limit_prevents_consumer_start_and_leaves_no_partial_inputs(limits, tmp_path):
    result = run(workflow(), executor="in-process", artifact_limits=limits, workdir=tmp_path)

    assert result.tasks["build"].phase is Phase.SUCCEEDED
    assert result.tasks["edit"].phase is Phase.ERROR
    assert result.tasks["edit"].exit_code is None
    assert result.run_dir is not None
    assert not (result.run_dir / "edit/in/report").exists()
    assert not (result.run_dir / "edit/in/data").exists()
