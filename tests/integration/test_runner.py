"""End-to-end runs that execute task code with the real executors."""

import socket

import pytest
from fixtures import workflows

from hera_local_runner import Phase
from hera_local_runner import run

EXECUTORS = ["subprocess", "in-process"]


@pytest.mark.parametrize("executor", EXECUTORS)
def test_linear_dag_passes_results_between_tasks(executor):
    result = run(workflows.linear, executor=executor)

    assert result.succeeded
    assert [t.result for t in result.tasks.values()] == ["2", "12", "13"]
    assert result.tasks["second"].inputs == {"a": "2", "b": "10"}


@pytest.mark.parametrize("executor", EXECUTORS)
def test_workflow_arguments_override_defaults(executor):
    result = run(workflows.linear, {"start": 5}, executor=executor)

    assert result.parameters == {"start": "5"}
    assert result.tasks["third"].result == "17"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_diamond_dag_joins_both_branches(executor):
    result = run(workflows.diamond, executor=executor)

    assert result.succeeded
    assert result.tasks["bottom"].result == "3+4"


def test_independent_tasks_run_in_parallel_within_the_limit(tmp_path):
    result = run(workflows.parallel, {"log_dir": str(tmp_path)}, max_parallel=2)

    assert result.succeeded
    intervals = [tuple(map(float, path.read_text().split())) for path in tmp_path.iterdir()]
    peak = max(sum(1 for start, end in intervals if start <= moment < end) for moment, _ in intervals)
    assert peak == 2


def test_in_process_executor_runs_one_task_at_a_time(tmp_path):
    result = run(workflows.parallel, {"log_dir": str(tmp_path)}, executor="in-process", max_parallel=4)

    assert result.succeeded
    intervals = sorted(tuple(map(float, path.read_text().split())) for path in tmp_path.iterdir())
    assert all(previous[1] <= current[0] for previous, current in zip(intervals, intervals[1:], strict=False))


@pytest.mark.parametrize("executor", EXECUTORS)
def test_failed_task_reports_exit_code_and_stderr(executor):
    result = run(workflows.failing, executor=executor)

    assert result.phase is Phase.FAILED
    broken = result.tasks["broken"]
    assert broken.exit_code == 3
    assert "boom" in broken.stderr
    assert result.tasks["after"].phase is Phase.OMITTED
    assert [t.name for t in result.failed_tasks] == ["broken"]


@pytest.mark.parametrize("executor", EXECUTORS)
def test_steps_run_groups_in_order(executor):
    result = run(workflows.steps, executor=executor)

    assert result.succeeded
    assert result.tasks["two"].result == "3"
    assert result.tasks["three"].result == "4"


def test_script_entrypoint_takes_inputs_from_workflow_parameters():
    result = run(workflows.script_entry)

    assert result.tasks["add"].result == "42"


def test_result_reports_host_python_instead_of_image():
    result = run(workflows.script_entry)

    assert any("declares image 'python:3.10'" in w and "host Python" in w for w in result.warnings)


def test_workdir_keeps_task_files(tmp_path):
    result = run(workflows.diamond, workdir=tmp_path)

    assert result.run_dir is not None
    assert result.run_dir.parent == tmp_path
    assert {p.name for p in result.run_dir.iterdir()} == {"top", "left", "right", "bottom"}
    assert (result.run_dir / "top" / "script.py").exists()


def test_temporary_run_directory_is_removed():
    assert run(workflows.linear).run_dir is None


def test_run_does_not_open_network_connections(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the runner opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)

    assert run(workflows.linear, executor="in-process").succeeded


def test_manifest_input_is_not_mutated():
    manifest = workflows.linear.to_dict()
    snapshot = repr(manifest)
    run(manifest)

    assert repr(manifest) == snapshot
