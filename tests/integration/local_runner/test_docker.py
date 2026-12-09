"""Opt-in integration against a local Docker Linux daemon."""

import os
import re
import subprocess
import time
from concurrent.futures import CancelledError
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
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
