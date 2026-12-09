"""Opt-in integration against a local Docker Linux daemon."""

import os
import re
import subprocess
import time
from concurrent.futures import CancelledError
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from runpy import run_path
from threading import Event

import pytest
from fixtures.workflows import hera_pilot_artifact_passing
from fixtures.workflows import hera_pilot_container_diamond
from hera.workflows import Workflow

from hera_extensions.local_runner import ArtifactLimits
from hera_extensions.local_runner import LocalRunnerError
from hera_extensions.local_runner import Phase
from hera_extensions.local_runner import UnsupportedWorkflowError
from hera_extensions.local_runner import run
from hera_extensions.local_runner import validate

IMAGE = "busybox:1.37"
LIMITS = ArtifactLimits(max_artifacts=4, max_artifact_bytes=64, max_total_bytes=256)
requires_docker = pytest.mark.skipif(os.environ.get("HERA_EXTENSIONS_TEST_DOCKER") != "1", reason="opt-in Docker tests")


@requires_docker
def test_pilot_container_diamond_passes_the_branch_label_in_args():
    result = run(hera_pilot_container_diamond.workflow, container_runtime="docker")

    assert result.succeeded, result.failed_tasks
    assert {name: task.result for name, task in result.tasks.items()} == {"A": "A", "B": "B", "C": "C", "D": "D"}


@requires_docker
def test_pilot_container_steps_pass_artifact_bytes_via_relative_paths():
    result = run(
        hera_pilot_artifact_passing.workflow,
        container_runtime="docker",
        artifact_limits=LIMITS,
    )

    assert result.succeeded, result.failed_tasks
    assert result.tasks["generate-artifact"].stdout == result.tasks["consume-artifact"].stdout == "hello world\n"


@pytest.fixture
def upstream_artifact_passing():
    source = Path(__file__).parents[2] / "fixtures/upstream/artifact_passing.py.txt"
    manifest = run_path(str(source))["w"].to_dict()
    # Use the same cached BusyBox tag as the other live cases, without rewriting any paths or commands.
    for template in manifest["spec"]["templates"]:
        if "container" in template:
            template["container"]["image"] = IMAGE
    return manifest


@requires_docker
@pytest.mark.parametrize("retain", [False, True])
def test_pilot_upstream_artifact_passing_preserves_absolute_paths(upstream_artifact_passing, retain, tmp_path):
    result = run(
        upstream_artifact_passing,
        container_runtime="docker",
        artifact_limits=ArtifactLimits(max_artifacts=2, max_artifact_bytes=12, max_total_bytes=24),
        workdir=tmp_path if retain else None,
    )

    assert result.succeeded, result.failed_tasks
    producer = result.tasks["generate-artifact"]
    assert producer.stdout == result.tasks["consume-artifact"].stdout == "hello world\n"
    (artifact,) = producer.output_artifacts
    assert (artifact.name, artifact.relative_path, artifact.kind, artifact.size_bytes) == (
        "hello-art",
        "/tmp/hello_world.txt",
        "file",
        12,
    )
    if retain:
        assert result.run_dir is not None
        assert artifact.path is not None and artifact.path.is_relative_to(result.run_dir)
        assert artifact.path.read_bytes() == b"hello world\n"
    else:
        assert artifact.path is None


@requires_docker
@pytest.mark.parametrize(
    ("destination", "limits", "expected_error"),
    [
        ("/tmp/message", ArtifactLimits(max_artifacts=1, max_artifact_bytes=64, max_total_bytes=256), "max_artifacts"),
        ("/tmp/message", ArtifactLimits(max_artifacts=4, max_artifact_bytes=64, max_total_bytes=23), "max_total_bytes"),
        ("/tmp/missing-parent/message", LIMITS, "/tmp/missing-parent"),
    ],
    ids=["count", "total-bytes", "missing-parent"],
)
def test_docker_absolute_input_staging_failure_prevents_command(
    upstream_artifact_passing, destination, limits, expected_error
):
    reader = next(
        template
        for template in upstream_artifact_passing["spec"]["templates"]
        if template["name"] == "print-message-from-file"
    )
    reader["inputs"]["artifacts"][0]["path"] = destination
    reader["container"]["args"] = ["echo started; cat /tmp/message"]

    result = run(upstream_artifact_passing, container_runtime="docker", artifact_limits=limits)

    producer = result.tasks["generate-artifact"]
    assert producer.phase is Phase.SUCCEEDED
    assert producer.output_artifacts[0].size_bytes == 12
    consumer = result.tasks["consume-artifact"]
    assert consumer.phase is Phase.ERROR and consumer.exit_code is None
    assert consumer.message is not None and expected_error in consumer.message
    assert not consumer.stdout


def container(command, **fields):
    return {
        "name": "worker",
        "container": {"image": IMAGE, "command": ["/bin/sh", "-eu", "-c"], "args": [command]},
        **fields,
    }


def workflow(entrypoint, *templates):
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {"name": "docker-local"},
        "spec": {"entrypoint": entrypoint, "templates": list(templates)},
    }


def assert_container_removed(container_id):
    assert re.fullmatch(r"[0-9a-f]{12}", container_id), container_id
    processes = subprocess.run(
        ["docker", "ps", "--all", "--quiet", "--filter", f"id={container_id}"],
        check=True,
        text=True,
        capture_output=True,
        timeout=5,
    )
    assert not processes.stdout.strip()


def test_container_opt_in_is_required_but_validation_is_offline(monkeypatch, tmp_path):
    manifest = workflow("worker", container("true"))
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    monkeypatch.setenv("DOCKER_HOST", "tcp://127.0.0.1:1")

    assert any(issue.location == "spec.templates[worker].container" for issue in validate(manifest))
    assert validate(manifest, container_runtime="docker") == []
    with pytest.raises(UnsupportedWorkflowError):
        run(manifest, workdir=tmp_path)
    assert not list(tmp_path.iterdir())


def test_docker_opt_in_does_not_access_daemon_for_host_only_workflow(monkeypatch):
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    monkeypatch.setenv("DOCKER_HOST", "tcp://127.0.0.1:1")
    script = {"name": "host", "script": {"image": "python:3.12", "source": "print(6 * 7)"}}

    result = run(workflow("host", script), executor="in-process", container_runtime="docker")

    assert result.succeeded and result.tasks["host"].result == "42"


@requires_docker
@pytest.mark.parametrize(("retain", "exit_code"), [(False, 0), (True, 0), (False, 7), (True, 7)])
def test_artifacts_pass_between_host_and_docker_and_workspaces_follow_retention(
    retain, exit_code, tmp_path, monkeypatch
):
    monkeypatch.setenv("HERA_DOCKER_TEST_SECRET", "not-for-the-container")
    emitter = {
        "name": "emit",
        "script": {
            "image": "python:3.12",
            "source": "from pathlib import Path\nPath('raw').write_bytes(b'run\\n')\nprint(Path.cwd())\n",
        },
        "outputs": {"artifacts": [{"name": "data", "path": "raw"}]},
    }
    worker = container(
        'test -z "${HERA_DOCKER_TEST_SECRET+x}"\n'
        "test \"$(ip -o link show up | cut -d: -f2 | tr -d ' ')\" = lo\n"
        'test "$PWD" = /workspace\n'
        "cat /etc/hostname\n"
        "cat raw >processed\n"
        "printf '%s\\n' \"$1\" >>processed\n"
        "printf '17\\n' >count\n"
        f"exit {exit_code}\n",
        inputs={"parameters": [{"name": "suffix"}], "artifacts": [{"name": "data", "path": "raw"}]},
        outputs={
            "artifacts": [{"name": "data", "path": "processed"}],
            "parameters": [{"name": "count", "valueFrom": {"path": "count"}}],
        },
    )
    worker["container"]["args"].extend(["job", "{{inputs.parameters.suffix}}"])
    reader = {
        "name": "read",
        "inputs": {"parameters": [{"name": "count"}], "artifacts": [{"name": "data", "path": "final"}]},
        "script": {
            "image": "python:3.12",
            "source": "from pathlib import Path\nprint(Path('final').read_text(), end='')\n"
            "print(int('{{inputs.parameters.count}}') + 1)\n",
        },
    }
    main = {
        "name": "main",
        "dag": {
            "tasks": [
                {"name": "emit", "template": "emit"},
                {
                    "name": "worker",
                    "template": "worker",
                    "depends": "emit",
                    "arguments": {
                        "parameters": [{"name": "suffix", "value": "$kept as data"}],
                        "artifacts": [{"name": "data", "from": "{{tasks.emit.outputs.artifacts.data}}"}],
                    },
                },
                {
                    "name": "read",
                    "template": "read",
                    "depends": "worker",
                    "arguments": {
                        "parameters": [{"name": "count", "value": "{{tasks.worker.outputs.parameters.count}}"}],
                        "artifacts": [{"name": "data", "from": "{{tasks.worker.outputs.artifacts.data}}"}],
                    },
                },
            ]
        },
    }

    result = run(
        Workflow.from_dict(workflow("main", main, emitter, worker, reader)),
        container_runtime="docker",
        workdir=tmp_path / "with,comma" if retain else None,
        artifact_limits=LIMITS,
    )

    task = result.tasks["worker"]
    assert task.exit_code == exit_code, result.failed_tasks
    assert_container_removed(task.stdout.strip())
    root = Path(result.tasks["emit"].stdout.strip()).parent
    assert root.exists() is retain
    if retain:
        assert (root / "worker/processed").read_text() == "run\n$kept as data\n"
    if exit_code == 0:
        assert result.succeeded, result.failed_tasks
        assert result.tasks["read"].result == "run\n$kept as data\n18"
        assert task.output_parameters == {"count": "17"}
        snapshot = task.output_artifacts[0].path
        if retain:
            assert snapshot is not None and snapshot.read_text() == "run\n$kept as data\n"
        else:
            assert snapshot is None
    else:
        assert task.phase is Phase.FAILED
        assert result.tasks["read"].phase is Phase.OMITTED
        assert not task.output_artifacts and not task.output_parameters


@requires_docker
@pytest.mark.parametrize(
    ("create_data", "max_artifact_bytes", "max_total_bytes", "expected_limit"),
    [
        ("true", 64, 256, None),
        ("ln -s /tmp/target /tmp/data", 64, 256, None),
        ("mkdir /tmp/data", 64, 256, None),
        ("printf 12345 >/tmp/data", 4, 256, "max_artifact_bytes"),
        ("printf 123 >/tmp/data", 64, 4, "max_total_bytes"),
    ],
    ids=["missing", "symlink", "directory", "per-artifact-bytes", "total-bytes"],
)
def test_docker_absolute_output_failure_rolls_back_publication_and_removes_container(
    create_data, max_artifact_bytes, max_total_bytes, expected_limit, tmp_path
):
    worker = container(
        f"cat /etc/hostname; printf ok >first; printf target >/tmp/target; printf 7 >count; {create_data}",
        outputs={
            "artifacts": [{"name": "first", "path": "first"}, {"name": "data", "path": "/tmp/data"}],
            "parameters": [{"name": "count", "valueFrom": {"path": "count"}}],
        },
    )

    result = run(
        workflow("worker", worker),
        container_runtime="docker",
        artifact_limits=ArtifactLimits(
            max_artifacts=4, max_artifact_bytes=max_artifact_bytes, max_total_bytes=max_total_bytes
        ),
        workdir=tmp_path,
    )

    task = result.tasks["worker"]
    assert task.phase is Phase.ERROR and task.exit_code == 0
    assert task.message is not None and "data" in task.message
    if expected_limit is not None:
        assert expected_limit in task.message
    assert not task.output_artifacts and not task.output_parameters
    assert result.run_dir is not None
    assert not list((result.run_dir / ".artifacts").rglob("*"))
    assert_container_removed(task.stdout.strip())


@requires_docker
def test_docker_on_error_retries_absolute_output_collection(tmp_path):
    worker = container(
        "cat /etc/hostname >>attempts; printf ok >first; printf 7 >count; "
        "if test -e attempted; then printf data >/tmp/data; else touch attempted; fi",
        retryStrategy={"limit": 1, "retryPolicy": "OnError"},
        outputs={
            "artifacts": [{"name": "first", "path": "first"}, {"name": "data", "path": "/tmp/data"}],
            "parameters": [{"name": "count", "valueFrom": {"path": "count"}}],
        },
    )

    result = run(
        workflow("worker", worker),
        container_runtime="docker",
        artifact_limits=ArtifactLimits(max_artifacts=2, max_artifact_bytes=4, max_total_bytes=6),
        workdir=tmp_path,
    )

    task = result.tasks["worker"]
    assert task.phase is Phase.SUCCEEDED, task.message
    assert task.output_parameters == {"count": "7"}
    assert result.run_dir is not None
    first, second = (result.run_dir / "worker/attempts").read_text().splitlines()
    assert first != second
    assert_container_removed(first)
    assert_container_removed(second)
    data = next(artifact for artifact in task.output_artifacts if artifact.name == "data")
    assert data.path is not None and data.path.read_bytes() == b"data"


@requires_docker
def test_docker_absolute_input_is_restaged_on_retry_between_relative_host_artifacts(tmp_path):
    producer = {
        "name": "produce",
        "script": {
            "image": "python:3.12",
            "source": "from pathlib import Path\nPath('original').write_bytes(b'original\\n')\n",
        },
        "outputs": {"artifacts": [{"name": "payload", "path": "original"}]},
    }
    worker = container(
        "cat /etc/hostname >>attempts\n"
        "if [ ! -f attempted ]; then\n"
        "    touch attempted\n"
        "    printf changed >/tmp/in\n"
        "    printf stale >/tmp/out\n"
        "    exit 7\n"
        "fi\n"
        "test ! -e /tmp/out\n"
        "cat /tmp/in >/tmp/out\n",
        retryStrategy={"limit": 1},
        inputs={"artifacts": [{"name": "payload", "path": "/tmp/in"}]},
        outputs={"artifacts": [{"name": "payload", "path": "/tmp/out"}]},
    )
    reader = {
        "name": "read",
        "script": {
            "image": "python:3.12",
            "source": "from pathlib import Path\nprint(Path('received').read_text(), end='')\n",
        },
        "inputs": {"artifacts": [{"name": "payload", "path": "received"}]},
    }
    main = {
        "name": "main",
        "steps": [
            [{"name": "produce", "template": "produce"}],
            [
                {
                    "name": "worker",
                    "template": "worker",
                    "arguments": {
                        "artifacts": [{"name": "payload", "from": "{{steps.produce.outputs.artifacts.payload}}"}],
                    },
                }
            ],
            [
                {
                    "name": "read",
                    "template": "read",
                    "arguments": {
                        "artifacts": [{"name": "payload", "from": "{{steps.worker.outputs.artifacts.payload}}"}],
                    },
                }
            ],
        ],
    }

    result = run(
        workflow("main", main, producer, worker, reader),
        container_runtime="docker",
        artifact_limits=LIMITS,
        workdir=tmp_path,
    )

    assert result.succeeded, result.failed_tasks
    assert result.tasks["read"].stdout == "original\n"
    assert result.run_dir is not None
    first, second = (result.run_dir / "worker/attempts").read_text().splitlines()
    assert first != second
    assert_container_removed(first)
    assert_container_removed(second)


@requires_docker
def test_cancellation_removes_an_active_container(tmp_path):
    manifest = workflow("worker", container("cat /etc/hostname >started; exec sleep 60"))
    cancel = Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(run, manifest, container_runtime="docker", workdir=tmp_path, cancel_event=cancel)
        deadline = time.monotonic() + 10
        container_id = ""
        try:
            while not future.done() and time.monotonic() < deadline:
                if marker := next(tmp_path.glob("worker-*/worker/started"), None):
                    if container_id := marker.read_text().strip():
                        break
                time.sleep(0.025)
        finally:
            cancel.set()
        with pytest.raises(CancelledError):
            future.result(timeout=8)

    assert_container_removed(container_id)


@requires_docker
def test_container_deadline_terminates_and_removes_the_container():
    warm = run(workflow("worker", container("true")), container_runtime="docker")
    assert warm.succeeded, warm.failed_tasks
    manifest = workflow("worker", container("cat /etc/hostname; exec sleep 60", timeout="3s"))

    result = run(manifest, container_runtime="docker")

    task = result.tasks["worker"]
    assert task.phase is Phase.FAILED
    assert task.message == "template timeout 3s exceeded"
    assert_container_removed(task.stdout.strip())


@requires_docker
def test_container_launch_failure_is_not_a_command_exit():
    spec = container("true")
    spec["container"]["command"] = ["/there-is-no-such-executable"]

    result = run(workflow("worker", spec), container_runtime="docker")

    task = result.tasks["worker"]
    assert task.phase is Phase.ERROR and task.exit_code is None
    assert task.message is not None and "there-is-no-such-executable" in task.message


@requires_docker
def test_remote_docker_endpoint_is_rejected_before_workspace_creation(monkeypatch, tmp_path):
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    monkeypatch.setenv("DOCKER_HOST", "tcp://127.0.0.1:1")

    with pytest.raises(LocalRunnerError, match="local|Unix"):
        run(workflow("worker", container("true")), container_runtime="docker", workdir=tmp_path)

    assert not list(tmp_path.iterdir())
