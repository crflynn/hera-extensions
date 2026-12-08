"""End-to-end runs that execute task code with the real executors."""

import copy
import json
import socket
from concurrent.futures import CancelledError
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import Any

import pytest
from fixtures.workflows import argo_continue_on
from fixtures.workflows import argo_exit_handler_dag
from fixtures.workflows import argo_expression_string_comparison
from fixtures.workflows import argo_expression_variable_reference
from fixtures.workflows import argo_expression_when
from fixtures.workflows import argo_pending_timeout
from fixtures.workflows import argo_retry_backoff
from fixtures.workflows import argo_task_status_when
from fixtures.workflows import argo_template_timeout
from fixtures.workflows import argo_template_timeout_duration
from fixtures.workflows import argo_workflow_error_status
from fixtures.workflows import argo_workflow_status_arguments
from fixtures.workflows import argo_workflow_timeout
from fixtures.workflows import dag_dependencies_list
from fixtures.workflows import dag_fail_fast_disabled
from fixtures.workflows import dag_fan_in
from fixtures.workflows import dag_parallel_tasks
from fixtures.workflows import dag_task_failure
from fixtures.workflows import dag_task_results
from fixtures.workflows import hera_complex_deps
from fixtures.workflows import hera_dag_fanout_statuses
from fixtures.workflows import hera_diamond
from fixtures.workflows import hera_dynamic_dag_fanout
from fixtures.workflows import hera_dynamic_dag_with_param_input
from fixtures.workflows import hera_dynamic_dag_with_sequence
from fixtures.workflows import hera_dynamic_dag_with_sequence_bounds
from fixtures.workflows import hera_dynamic_dag_with_sequence_multiple_bounds
from fixtures.workflows import hera_dynamic_dag_with_sequence_parameter
from fixtures.workflows import hera_dynamic_steps_with_param
from fixtures.workflows import hera_dynamic_steps_with_param_input
from fixtures.workflows import hera_dynamic_steps_with_sequence
from fixtures.workflows import hera_dynamic_steps_with_sequence_bounds
from fixtures.workflows import hera_dynamic_steps_with_sequence_input
from fixtures.workflows import hera_dynamic_steps_with_sequence_parameter
from fixtures.workflows import hera_exit_handler
from fixtures.workflows import hera_item_field_mapping
from fixtures.workflows import hera_nested_dag
from fixtures.workflows import hera_nested_steps
from fixtures.workflows import hera_retry_strategy
from fixtures.workflows import hera_static_dag_fanout
from fixtures.workflows import hera_static_dag_with_items
from fixtures.workflows import hera_static_dag_with_sequence
from fixtures.workflows import hera_static_fanout
from fixtures.workflows import hera_status_failure
from fixtures.workflows import hera_status_success
from fixtures.workflows import hera_steps_when
from fixtures.workflows import hera_task_result
from fixtures.workflows import hera_when
from fixtures.workflows import input_parameter_defaults
from fixtures.workflows import nested_dag
from fixtures.workflows import nested_failure
from fixtures.workflows import nested_steps
from fixtures.workflows import runner_script
from fixtures.workflows import runner_script_failure
from fixtures.workflows import script_entrypoint
from fixtures.workflows import steps_failure
from fixtures.workflows import steps_parallel_groups
from fixtures.workflows import workflow_parameters

from hera_extensions.local_runner import Phase
from hera_extensions.local_runner import run

EXECUTORS = ["subprocess", "in-process"]


def overlap_peak(log_dir) -> int:
    intervals = [tuple(map(float, path.read_text().split())) for path in log_dir.iterdir()]
    return max(sum(1 for start, end in intervals if start <= moment < end) for moment, _ in intervals)


@pytest.mark.parametrize("executor", EXECUTORS)
def test_dag_task_results_pass_between_tasks(executor):
    result = run(dag_task_results.workflow, executor=executor)

    assert result.succeeded
    assert [t.result for t in result.tasks.values()] == ["2", "12", "13"]
    assert result.tasks["second"].inputs == {"a": "2", "b": "10"}


@pytest.mark.parametrize("executor", EXECUTORS)
def test_dag_fan_in_joins_both_branches(executor):
    result = run(dag_fan_in.workflow, executor=executor)

    assert result.succeeded
    assert result.tasks["bottom"].result == "3+4"


@pytest.mark.parametrize("executor", EXECUTORS)
@pytest.mark.parametrize(
    "workflow,expected",
    [
        (hera_diamond.workflow, ["task:start", "task:left", "task:right", "task:finish"]),
        (
            hera_nested_dag.workflow,
            ["task:first-one", "task:second-one", "task:first-two", "task:second-two"],
        ),
        (
            hera_nested_steps.workflow,
            ["task:first-one", "task:second-one", "task:first-two", "task:second-two"],
        ),
        (hera_task_result.workflow, ["42", "42"]),
    ],
    ids=["script-diamond", "nested-dag", "nested-steps", "task-result"],
)
def test_hera_documented_examples_execute(workflow, expected, executor):
    result = run(workflow, executor=executor)

    assert result.succeeded
    assert sorted(task.result for task in result.tasks.values() if task.result is not None) == sorted(expected)
    if workflow is hera_task_result.workflow:
        assert result.tasks["consume"].inputs == {"value": "42"}


@pytest.mark.parametrize("executor", EXECUTORS)
def test_when_runs_only_the_matching_branch(executor):
    result = run(hera_when.workflow, executor=executor)

    assert result.succeeded
    assert result.tasks["choose.heads"].phase is Phase.SUCCEEDED
    assert result.tasks["choose.heads"].result == "heads branch"
    assert result.tasks["choose.tails"].phase is Phase.SKIPPED
    assert result.tasks["choose.tails"].stdout == ""
    assert result.tasks["choose.tails"].exit_code is None
    assert result.failed_tasks == []
    assert result.tasks["choose.after-tails"].phase is Phase.OMITTED
    assert result.tasks["choose.after-skipped"].phase is Phase.SUCCEEDED
    assert result.tasks["choose.after-omitted"].phase is Phase.SUCCEEDED
    assert result.tasks["choose.not-tails"].phase is Phase.SUCCEEDED
    assert result.tasks["choose.not-tails"].result == "heads branch"
    assert result.tasks["choose.workflow-side"].phase is Phase.SUCCEEDED
    assert result.tasks["choose.workflow-side"].result == "heads branch"
    assert result.tasks["choose.not-workflow-side"].phase is Phase.SKIPPED
    assert result.tasks["choose.input-side"].phase is Phase.SUCCEEDED
    assert result.tasks["choose.input-side"].result == "heads branch"
    assert result.tasks["choose.not-input-side"].phase is Phase.SKIPPED


@pytest.mark.parametrize("executor", EXECUTORS)
@pytest.mark.parametrize(
    "workflow,phase,selected",
    [
        (hera_status_success.workflow, Phase.SUCCEEDED, "success"),
        (hera_status_failure.workflow, Phase.FAILED, "failure"),
    ],
    ids=["success-hook", "failure-hook"],
)
def test_hera_status_callbacks_run_for_matching_task_result(workflow, phase, selected, executor):
    result = run(workflow, executor=executor)

    assert result.phase is phase
    assert result.tasks["random"].phase is (Phase.SUCCEEDED if selected == "success" else Phase.FAILED)
    assert result.tasks[selected].phase is Phase.SUCCEEDED
    assert result.tasks[selected].result == f"{selected} handler"
    assert result.tasks["failure" if selected == "success" else "success"].phase is Phase.OMITTED
    assert [task.name for task in result.failed_tasks] == (["random"] if phase is Phase.FAILED else [])


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_on_exit_runs_after_failure(executor):
    result = run(hera_exit_handler.workflow, executor=executor)

    assert result.phase is Phase.FAILED
    assert result.tasks["fail"].phase is Phase.FAILED
    assert result.tasks["onExit.notify"].phase is Phase.SUCCEEDED
    assert result.tasks["onExit.notify"].result == "cleanup"
    assert result.tasks["onExit.celebrate"].phase is Phase.SKIPPED
    assert result.tasks["onExit.cry"].phase is Phase.SUCCEEDED


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_on_exit_runs_after_success(executor):
    manifest = hera_exit_handler.workflow.to_dict()
    manifest["spec"]["entrypoint"] = "main-success"

    result = run(manifest, executor=executor)

    assert result.succeeded
    assert result.tasks["succeed"].phase is Phase.SUCCEEDED
    assert result.tasks["onExit.notify"].phase is Phase.SUCCEEDED
    assert result.tasks["onExit.notify"].result == "cleanup"
    assert result.tasks["onExit.celebrate"].phase is Phase.SUCCEEDED
    assert result.tasks["onExit.cry"].phase is Phase.SKIPPED


@pytest.mark.parametrize("executor", EXECUTORS)
def test_argo_dag_exit_handler_branches_on_workflow_status(executor):
    result = run(argo_exit_handler_dag.workflow, executor=executor)

    assert result.phase is Phase.FAILED
    assert result.tasks["fail"].phase is Phase.FAILED
    assert result.tasks["onExit.notify"].result == "Failed Failed"
    assert result.tasks["onExit.celebrate"].phase is Phase.SKIPPED
    assert result.tasks["onExit.cry"].result == "boohoo"


@pytest.mark.parametrize(
    ("executor", "phase", "status", "branch"),
    [
        ("in-process", Phase.ERROR, "Error", "error"),
        ("subprocess", Phase.FAILED, "Failed", "failed"),
    ],
)
def test_argo_exit_handler_observes_error_and_failed_status(executor, phase, status, branch):
    result = run(argo_workflow_error_status.workflow, executor=executor)

    assert result.phase is phase
    assert result.tasks["onExit.notify"].result == status
    assert result.tasks[f"onExit.{branch}"].phase is Phase.SUCCEEDED
    for other in {"error", "failed", "succeeded"} - {branch}:
        assert result.tasks[f"onExit.{other}"].phase is Phase.SKIPPED


@pytest.mark.parametrize("executor", EXECUTORS)
def test_argo_workflow_status_is_interpolated_in_entrypoint_task_arguments(executor):
    result = run(argo_workflow_status_arguments.workflow, executor=executor)

    assert result.succeeded
    assert result.tasks["dag-status"].result == "Running"
    assert result.tasks["steps-status.step-status"].result == "Running"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_argo_task_and_step_status_references(executor):
    result = run(argo_task_status_when.workflow, executor=executor)

    assert result.succeeded
    assert result.tasks["dag-match"].phase is Phase.SUCCEEDED
    assert result.tasks["dag-skip"].phase is Phase.SKIPPED
    assert result.tasks["steps-container.step-match"].phase is Phase.SUCCEEDED
    assert result.tasks["steps-container.step-skip"].phase is Phase.SKIPPED
    assert result.tasks["dag-status-argument"].result == "Succeeded"
    assert result.tasks["steps-container.step-status-argument"].result == "Succeeded"
    assert result.tasks["dag-expression-status-argument"].result == "Succeeded"
    assert result.tasks["steps-container.step-expression-status-argument"].result == "Succeeded"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_argo_direct_expression_variable_reference_runs(executor):
    result = run(argo_expression_variable_reference.workflow, executor=executor)

    assert result.succeeded
    assert result.tasks["emit"].result == "hello"


@pytest.mark.parametrize("executor", EXECUTORS)
@pytest.mark.parametrize(
    ("message", "argument", "output"), [("hello", "true", "false"), ("she's here", "false", "true")]
)
def test_argo_expression_string_comparison_runs(executor, message, argument, output):
    result = run(argo_expression_string_comparison.workflow, {"message": message}, executor=executor)

    assert result.succeeded
    assert result.tasks["emit"].inputs == {"message": argument}
    assert result.tasks["emit"].result == output


@pytest.mark.parametrize("executor", EXECUTORS)
@pytest.mark.parametrize(("message", "branch"), [("example", "matches"), ("she's here", "dag.differs")])
def test_argo_expression_when_handles_quotes(executor, message, branch):
    result = run(argo_expression_when.workflow, {"may-contain-quotes": message}, executor=executor)

    assert result.succeeded
    assert result.tasks[branch].result == "selected"
    other_branch = "dag.differs" if branch == "matches" else "matches"
    assert result.tasks[other_branch].phase is Phase.SKIPPED


@pytest.mark.parametrize("executor", EXECUTORS)
def test_argo_pending_timeout_fails_task_waiting_for_executor_slot(executor):
    result = run(argo_pending_timeout.workflow, executor=executor, max_parallel=1)

    assert result.phase is Phase.FAILED
    assert result.tasks["a-slow"].phase is Phase.SUCCEEDED
    assert result.tasks["a-slow"].result == "finished"
    assert result.tasks["b-pending"].phase is Phase.FAILED
    assert result.tasks["b-pending"].message == "pending timeout 0.1s exceeded"


def test_argo_template_timeout_terminates_subprocess():
    result = run(argo_template_timeout.workflow, executor="subprocess")

    assert result.phase is Phase.FAILED
    assert result.tasks["sleep"].phase is Phase.FAILED
    assert result.tasks["sleep"].message == "activeDeadlineSeconds 1 exceeded"
    assert result.tasks["sleep"].result is None


def test_cancel_event_terminates_an_active_subprocess():
    workflow: dict[str, Any] = copy.deepcopy(argo_template_timeout.workflow)
    script = workflow["spec"]["templates"][0]
    del script["activeDeadlineSeconds"]
    cancel_event = Event()
    with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(5)
        script["script"]["source"] = (
            "import socket\n"
            f"with socket.create_connection({listener.getsockname()!r}, timeout=4) as peer:\n"
            "    try:\n"
            "        peer.recv(1)\n"
            "    except TimeoutError:\n"
            "        peer.sendall(b'finished')\n"
        )
        result = pool.submit(run, workflow, executor="subprocess", cancel_event=cancel_event)
        with listener.accept()[0] as peer:
            peer.settimeout(5)
            cancel_event.set()
            with pytest.raises(CancelledError):
                result.result(timeout=5)
            assert peer.recv(8) == b""


def test_in_process_executor_rejects_template_timeout():
    result = run(argo_template_timeout.workflow, executor="in-process")

    assert result.tasks["sleep"].phase is Phase.ERROR
    message = result.tasks["sleep"].message
    assert message is not None
    assert "executor does not support activeDeadlineSeconds" in message


def test_argo_script_template_timeout_stops_subprocess_and_runs_on_exit():
    workflow: dict[str, Any] = copy.deepcopy(argo_template_timeout_duration.workflow)
    script = workflow["spec"]["templates"][0]
    script["timeout"] = "1.5s"
    script["script"]["source"] = "import time\nprint('started', flush=True)\ntime.sleep(5)\nprint('finished')"
    result = run(workflow, executor="subprocess")

    assert result.phase is Phase.FAILED
    assert result.tasks["sleep"].phase is Phase.FAILED
    assert result.tasks["sleep"].message == "template timeout 1.5s exceeded"
    assert result.tasks["sleep"].stdout == "started\n"
    assert result.tasks["onExit.notify"].result == "Failed"


def test_in_process_executor_cannot_enforce_script_template_timeout():
    result = run(argo_template_timeout_duration.workflow, executor="in-process")

    assert result.phase is Phase.ERROR
    assert result.tasks["sleep"].phase is Phase.ERROR
    message = result.tasks["sleep"].message
    assert message is not None
    assert "executor does not support" in message
    assert result.tasks["onExit.notify"].result == "Error"


def test_argo_workflow_deadline_stops_entrypoint_but_runs_on_exit():
    result = run(argo_workflow_timeout.workflow, executor="subprocess")

    assert result.phase is Phase.FAILED
    assert result.tasks["sleep"].phase is Phase.FAILED
    assert result.tasks["sleep"].message == "workflow activeDeadlineSeconds 2 exceeded"
    assert result.tasks["onExit.notify"].phase is Phase.SUCCEEDED
    assert result.tasks["onExit.notify"].result == "Failed"


def test_in_process_executor_cannot_enforce_workflow_deadline():
    result = run(argo_workflow_timeout.workflow, executor="in-process")

    assert result.phase is Phase.ERROR
    assert result.tasks["sleep"].phase is Phase.ERROR
    message = result.tasks["sleep"].message
    assert message is not None
    assert "executor does not support activeDeadlineSeconds" in message
    assert result.tasks["onExit.notify"].result == "Error"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_static_fanout_runs_each_item(executor):
    result = run(hera_static_fanout.workflow, executor=executor, max_parallel=1)

    assert result.succeeded
    assert result.tasks["print-message-loop-with-items-list[0]"].result == "hello world"
    assert result.tasks["print-message-loop-with-items-list[1]"].result == "goodbye world"
    assert result.tasks["print-message-loop-with-items-list[0]"].inputs == {"message": "hello world"}
    assert result.tasks["print-message-loop-with-items-dict[0]"].result == "{'message': 'hello world'}"
    assert result.tasks["print-message-loop-with-items-dict[1]"].result == "{'message': 'goodbye world'}"
    assert result.tasks["print-message-loop-with-items-dict[0]"].inputs == {"message": '{"message": "hello world"}'}
    assert result.tasks["print-message-loop-with-items-integers[0]"].inputs == {"message": "1"}
    assert result.tasks["print-message-loop-with-items-integers[0]"].result == "1"
    assert result.tasks["print-message-loop-with-items-integers[1]"].result == "2"
    assert result.tasks["print-message-loop-with-items-booleans[0]"].inputs == {"message": "true"}
    assert result.tasks["print-message-loop-with-items-booleans[0]"].result == "True"
    assert result.tasks["print-message-loop-with-items-booleans[1]"].inputs == {"message": "false"}
    assert result.tasks["print-message-loop-with-items-booleans[1]"].result == "False"
    assert result.tasks["print-message-loop-with-items-floats[0]"].inputs == {"message": "1.5"}
    assert result.tasks["print-message-loop-with-items-floats[0]"].result == "1.5"
    assert result.tasks["print-message-loop-with-items-floats[1]"].inputs == {"message": "2.25"}
    assert result.tasks["print-message-loop-with-items-floats[1]"].result == "2.25"
    assert result.tasks["print-message-loop-with-items-mixed-scalars[0]"].inputs == {"message": "hello"}
    assert result.tasks["print-message-loop-with-items-mixed-scalars[0]"].result == "hello"
    assert result.tasks["print-message-loop-with-items-mixed-scalars[1]"].inputs == {"message": "3"}
    assert result.tasks["print-message-loop-with-items-mixed-scalars[1]"].result == "3"
    assert result.tasks["print-message-loop-with-items-mixed-scalars[2]"].inputs == {"message": "true"}
    assert result.tasks["print-message-loop-with-items-mixed-scalars[2]"].result == "True"
    assert result.tasks["print-message-loop-with-items-mixed-scalars[3]"].inputs == {"message": "1.5"}
    assert result.tasks["print-message-loop-with-items-mixed-scalars[3]"].result == "1.5"
    assert result.tasks["print-message-loop-with-sequence-end[0]"].inputs == {"message": "1"}
    assert result.tasks["print-message-loop-with-sequence-end[0]"].result == "1"
    assert result.tasks["print-message-loop-with-sequence-end[2]"].inputs == {"message": "3"}
    assert result.tasks["print-message-loop-with-sequence-end[2]"].result == "3"
    assert result.tasks["print-message-loop-with-sequence-count[0]"].inputs == {"message": "4"}
    assert result.tasks["print-message-loop-with-sequence-count[0]"].result == "4"
    assert result.tasks["print-message-loop-with-sequence-count[1]"].inputs == {"message": "5"}
    assert result.tasks["print-message-loop-with-sequence-count[1]"].result == "5"
    assert result.tasks["print-message-loop-with-sequence-format[0]"].inputs == {"message": "2020-05-01"}
    assert result.tasks["print-message-loop-with-sequence-format[0]"].result == "2020-05-01"
    assert result.tasks["print-message-loop-with-sequence-format[2]"].inputs == {"message": "2020-05-03"}
    assert result.tasks["print-message-loop-with-sequence-format[2]"].result == "2020-05-03"
    assert result.tasks["print-message-loop-with-param[0]"].inputs == {"message": "hello"}
    assert result.tasks["print-message-loop-with-param[0]"].result == "hello"
    assert result.tasks["print-message-loop-with-param[1]"].inputs == {"message": "2"}
    assert result.tasks["print-message-loop-with-param[1]"].result == "2"
    assert result.tasks["print-message-loop-with-param[2]"].inputs == {"message": '{"message": "world"}'}
    assert result.tasks["print-message-loop-with-param[2]"].result == "{'message': 'world'}"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_static_fanout_mixes_scalars_and_objects(executor):
    result = run(hera_static_fanout.mixed_items_workflow, executor=executor, max_parallel=1)

    assert result.succeeded
    assert result.tasks["print-message-loop-with-items-mixed-scalars[4]"].inputs == {"message": '{"message": "world"}'}
    assert result.tasks["print-message-loop-with-items-mixed-scalars[4]"].result == "{'message': 'world'}"
    assert result.tasks["print-message-loop-with-items-mixed-scalars[5]"].inputs == {"message": "2"}
    assert result.tasks["print-message-loop-with-items-mixed-scalars[5]"].result == "2"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_static_dag_with_param_fans_out_and_joins_success(executor):
    result = run(hera_static_dag_fanout.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    for index, value in enumerate((1, 2, 3)):
        task = result.tasks[f"consume[{index}]"]
        assert task.inputs == {"value": str(value)}
        assert task.result == f"Received value: {value}!"
    assert result.tasks["finish"].result == "done"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dynamic_dag_with_param_uses_results_and_group_statuses(executor):
    result = run(hera_dynamic_dag_fanout.workflow, executor=executor, max_parallel=2)

    assert result.phase is Phase.FAILED
    assert result.tasks["consume"].phase is Phase.FAILED
    assert result.tasks["consume[0]"].result == "hello"
    assert result.tasks["consume[1]"].result == "world"
    assert result.tasks["consume[2]"].phase is Phase.FAILED
    assert result.tasks["after-any-succeeded"].result == "any succeeded"
    assert result.tasks["after-mixed-all-failed"].phase is Phase.OMITTED
    assert result.tasks["all-fail"].phase is Phase.FAILED
    assert result.tasks["all-fail[0]"].phase is Phase.FAILED
    assert result.tasks["all-fail[1]"].phase is Phase.FAILED
    assert result.tasks["after-all-failed"].result == "all failed"
    assert result.tasks["conditional"].phase is Phase.SUCCEEDED
    assert result.tasks["conditional[0]"].result == "hello"
    assert result.tasks["conditional[1]"].phase is Phase.SKIPPED
    assert result.tasks["conditional[2]"].phase is Phase.SKIPPED
    assert result.tasks["after-conditional-succeeded"].result == "conditional succeeded"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dynamic_dag_with_param_uses_parameter_and_input(executor):
    result = run(hera_dynamic_dag_with_param_input.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    for node_name in ("workflow-parameter", "dag-input"):
        assert [result.tasks[f"{node_name}[{index}]"].result for index in range(2)] == ["debian:9.1", "alpine:3.6"]


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_static_dag_with_items_fans_out_and_joins(executor):
    result = run(hera_static_dag_with_items.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    assert result.tasks["scalar-items[0]"].inputs == {"message": "hello world"}
    assert result.tasks["scalar-items[0]"].result == "hello world"
    assert result.tasks["scalar-items[1]"].result == "goodbye world"
    assert result.tasks["object-items[0]"].inputs == {"message": "hello object"}
    assert result.tasks["object-items[0]"].result == "hello object"
    assert result.tasks["object-items[1]"].result == "goodbye object"
    assert result.tasks["conditional-items[0]"].phase is Phase.SKIPPED
    assert result.tasks["conditional-items[1]"].phase is Phase.SUCCEEDED
    assert result.tasks["conditional-items[1]"].inputs == {"message": "run object", "state": "run"}
    assert result.tasks["conditional-items[1]"].result == "run object"
    assert result.tasks["finish"].result == "done"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_static_dag_with_sequence_expands_bounds_and_format(executor):
    result = run(hera_static_dag_with_sequence.workflow, executor=executor, max_parallel=3)

    assert result.succeeded
    assert result.tasks["t2[0]"].inputs == {"message": "1"}
    assert result.tasks["t2[2]"].result == "3"
    assert result.tasks["t3[0]"].result == "2020-05-01"
    assert result.tasks["t3[2]"].result == "2020-05-03"
    assert result.tasks["finish"].result == "done"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dynamic_dag_with_sequence_uses_task_result_count(executor):
    result = run(hera_dynamic_dag_with_sequence.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    assert [result.tasks[f"t2[{index}]"].result for index in range(3)] == ["0", "1", "2"]
    assert result.tasks["finish"].result == "done"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dynamic_dag_with_sequence_bounds_use_task_results(executor):
    result = run(hera_dynamic_dag_with_sequence_bounds.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    assert [result.tasks[f"start-range[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]
    assert [result.tasks[f"end-range[{index}]"].result for index in range(3)] == ["0", "1", "2"]
    assert result.tasks["finish"].result == "done"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dynamic_dag_with_sequence_multiple_bounds_use_task_results(executor):
    result = run(hera_dynamic_dag_with_sequence_multiple_bounds.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    assert [result.tasks[f"start-end-range[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]
    assert [result.tasks[f"start-count-range[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]

    assert [result.tasks[f"start-end-range-format[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dynamic_dag_with_sequence_uses_parameter_bounds(executor):
    result = run(hera_dynamic_dag_with_sequence_parameter.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    assert [result.tasks[f"workflow-parameter[{index}]"].result for index in range(3)] == ["200", "201", "202"]
    assert [result.tasks[f"dag-input[{index}]"].result for index in range(3)] == ["200", "201", "202"]
    assert [result.tasks[f"workflow-bounds[{index}]"].result for index in range(3)] == ["2", "3", "4"]
    assert [result.tasks[f"dag-input-bounds[{index}]"].result for index in range(3)] == ["2", "3", "4"]
    assert [result.tasks[f"workflow-format[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]
    assert [result.tasks[f"task-result-format[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]
    assert [result.tasks[f"dag-input-format[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]

    assert [result.tasks[f"workflow-bounds-format[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]
    assert [result.tasks[f"dag-input-bounds-format[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]
    assert [result.tasks[f"mixed-source-bounds-format[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dynamic_steps_with_sequence_uses_prior_step_result(executor):
    result = run(hera_dynamic_steps_with_sequence.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    assert [result.tasks[f"t2[{index}]"].result for index in range(3)] == ["0", "1", "2"]
    assert result.tasks["finish"].result == "done"
    assert [result.tasks[f"format-param[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]
    assert [result.tasks[f"format-result[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]
    assert [result.tasks[f"format-result-bounds[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dynamic_steps_with_sequence_bounds_use_prior_step_results(executor):
    result = run(hera_dynamic_steps_with_sequence_bounds.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    assert [result.tasks[f"start-range[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]
    assert [result.tasks[f"end-range[{index}]"].result for index in range(3)] == ["0", "1", "2"]
    assert [result.tasks[f"start-end-range[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]
    assert [result.tasks[f"start-count-range[{index}]"].result for index in range(3)] == ["2", "3", "4"]
    assert result.tasks["finish"].result == "done"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dynamic_steps_with_sequence_uses_workflow_parameter(executor):
    result = run(hera_dynamic_steps_with_sequence_parameter.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    assert [result.tasks[f"sequence-param[{index}]"].result for index in range(3)] == ["200", "201", "202"]
    assert result.tasks["finish"].result == "done"

    assert [result.tasks[f"sequence-param-format[{index}]"].result for index in range(3)] == [
        "item-200",
        "item-201",
        "item-202",
    ]


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dynamic_steps_with_sequence_uses_declared_input(executor):
    result = run(hera_dynamic_steps_with_sequence_input.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    assert [result.tasks[f"sequence-param[{index}]"].result for index in range(3)] == ["200", "201", "202"]
    assert [result.tasks[f"sequence-format[{index}]"].result for index in range(3)] == [
        "item-02",
        "item-03",
        "item-04",
    ]
    assert result.tasks["finish"].result == "done"
    assert [result.tasks[f"sequence-input-format[{index}]"].result for index in range(3)] == [
        "item-200",
        "item-201",
        "item-202",
    ]
    assert [result.tasks[f"mixed-source-bounds-format[{index}]"].result for index in range(3)] == [
        "item-200",
        "item-201",
        "item-202",
    ]


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dynamic_steps_with_param_uses_prior_step_result(executor):
    result = run(hera_dynamic_steps_with_param.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    assert [result.tasks[f"consume[{index}]"].result for index in range(2)] == ["hello", "world"]
    assert result.tasks["finish"].result == "done"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dynamic_steps_with_param_uses_declared_input_json_array(executor):
    result = run(hera_dynamic_steps_with_param_input.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    assert [result.tasks[f"test-linux[{index}]"].result for index in range(2)] == ["debian:9.1", "alpine:3.6"]
    assert [result.tasks[f"test-linux-workflow-parameter[{index}]"].result for index in range(2)] == [
        "debian:9.1",
        "alpine:3.6",
    ]


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_steps_when_conditions_skip_only_non_matching_steps(executor):
    result = run(hera_steps_when.workflow, executor=executor, max_parallel=2)

    assert result.succeeded
    assert result.tasks["from-step"].result == "step result"
    assert result.tasks["skip-step"].phase is Phase.SKIPPED
    assert result.tasks["from-input"].result == "step input"
    assert result.tasks["from-workflow"].result == "workflow parameter"
    assert result.tasks["not-tails"].result == "not tails"
    assert result.tasks["item-branch[0]"].result == "heads"
    assert result.tasks["item-branch[1]"].phase is Phase.SKIPPED
    assert result.tasks["workflow-running"].result == "workflow running"
    assert result.tasks["workflow-not-running"].phase is Phase.SKIPPED
    assert result.tasks["finish"].result == "done"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_script_retry_strategy_reports_final_failure(executor):
    result = run(hera_retry_strategy.workflow, executor=executor)

    assert result.phase is Phase.FAILED
    assert result.tasks["retry-script"].phase is Phase.FAILED
    assert result.tasks["retry-script"].exit_code == 1


@pytest.mark.parametrize("executor", EXECUTORS)
def test_argo_script_retry_backoff_reaches_final_failure(executor):
    result = run(argo_retry_backoff.workflow, executor=executor)

    assert result.phase is Phase.FAILED
    assert result.tasks["retry-script"].phase is Phase.FAILED
    assert result.tasks["retry-script"].exit_code == 1


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_dag_fanout_aggregate_statuses(executor):
    result = run(hera_dag_fanout_statuses.workflow, executor=executor, max_parallel=1)

    assert result.phase is Phase.FAILED
    assert result.tasks["some-succeed[0]"].phase is Phase.FAILED
    assert result.tasks["some-succeed[1]"].phase is Phase.SUCCEEDED
    assert result.tasks["all-fail[0]"].phase is Phase.FAILED
    assert result.tasks["all-fail[1]"].phase is Phase.FAILED
    assert result.tasks["failed-items[0]"].phase is Phase.FAILED
    assert result.tasks["failed-items[1]"].phase is Phase.SUCCEEDED
    assert result.tasks["errored-items[0]"].phase is Phase.SUCCEEDED
    assert result.tasks["errored-items[1]"].phase is Phase.SUCCEEDED
    assert result.tasks["mixed-items[0]"].phase is Phase.FAILED
    assert result.tasks["mixed-items[1]"].phase is Phase.SUCCEEDED
    assert result.tasks["skipped-items[0]"].phase is Phase.SKIPPED
    assert result.tasks["skipped-items[1]"].phase is Phase.SKIPPED
    assert result.tasks["any-succeeded"].result == "any succeeded"
    assert result.tasks["all-failed"].result == "all failed"
    assert result.tasks["failed"].result == "failed"
    assert result.tasks["errored"].phase is Phase.OMITTED
    assert result.tasks["mixed-errored"].phase is Phase.OMITTED
    assert result.tasks["mixed-failed"].result == "mixed failed"
    assert result.tasks["skipped-succeeded"].result == "skipped succeeded"
    assert result.tasks["skipped-status"].phase is Phase.OMITTED
    assert result.tasks["omitted-status"].phase is Phase.OMITTED


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_maps_static_item_fields_to_script_arguments(executor):
    result = run(hera_item_field_mapping.workflow, executor=executor)

    assert result.succeeded
    assert result.tasks["test-key-mapping[0]"].inputs == {"key_1": "value:1-1", "key_2": "value:2-1"}
    assert result.tasks["test-key-mapping[0]"].result == "value:1-1, value:2-1"
    assert result.tasks["test-key-mapping[3]"].result == "value:1-4, value:2-4"
    assert result.tasks["test-scalar-key-mapping[0]"].inputs == {"count": "1", "active": "true", "ratio": "1.5"}
    assert result.tasks["test-scalar-key-mapping[0]"].result == "1:True:1.5"
    assert result.tasks["test-scalar-key-mapping[1]"].inputs == {"count": "2", "active": "false", "ratio": "2.25"}
    assert result.tasks["test-scalar-key-mapping[1]"].result == "2:False:2.25"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_hera_complex_dependencies_join_after_one_branch_fails(executor):
    result = run(hera_complex_deps.workflow, executor=executor, max_parallel=1)

    assert result.phase is Phase.FAILED
    assert result.tasks["b"].phase is Phase.FAILED
    assert result.tasks["c"].phase is Phase.SUCCEEDED
    assert result.tasks["d"].phase is Phase.SUCCEEDED
    assert result.tasks["d"].result == "42"
    assert [task.name for task in result.failed_tasks] == ["b"]
    assert result.tasks["after-failed-not-succeeded"].phase is Phase.SUCCEEDED
    assert result.tasks["after-failed-not-succeeded"].result == "42"
    assert result.tasks["after-not-failed"].phase is Phase.OMITTED
    assert result.tasks["after-errored"].phase is Phase.OMITTED


@pytest.mark.parametrize("executor", EXECUTORS)
def test_dag_dependencies_list_waits_for_each_dependency(executor):
    result = run(dag_dependencies_list.workflow, executor=executor)

    assert result.tasks["combined"].result == "2+3"


def test_dag_parallel_tasks_run_within_the_limit(tmp_path):
    result = run(dag_parallel_tasks.workflow, {"log_dir": str(tmp_path)}, max_parallel=2)

    assert result.succeeded
    assert overlap_peak(tmp_path) == 2


def test_in_process_executor_runs_one_task_at_a_time(tmp_path):
    result = run(dag_parallel_tasks.workflow, {"log_dir": str(tmp_path)}, executor="in-process", max_parallel=4)

    assert result.succeeded
    assert overlap_peak(tmp_path) == 1


@pytest.mark.parametrize("executor", EXECUTORS)
def test_dag_task_failure_reports_exit_code_and_stderr(executor):
    result = run(dag_task_failure.workflow, executor=executor)

    assert result.phase is Phase.FAILED
    broken = result.tasks["broken"]
    assert broken.exit_code == 3
    assert "boom" in broken.stderr
    assert result.tasks["after"].phase is Phase.OMITTED
    assert [t.name for t in result.failed_tasks] == ["broken"]


@pytest.mark.parametrize("executor", EXECUTORS)
def test_dag_fail_fast_disabled_runs_independent_tasks(executor):
    result = run(dag_fail_fast_disabled.workflow, executor=executor, max_parallel=1)

    assert result.phase is Phase.FAILED
    assert result.tasks["independent"].result == "2"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_steps_parallel_groups_run_in_order(executor):
    result = run(steps_parallel_groups.workflow, executor=executor)

    assert result.succeeded
    assert result.tasks["two"].result == "3"
    assert result.tasks["three"].result == "4"


def test_steps_failure_finishes_the_group_then_stops():
    result = run(steps_failure.workflow)

    assert result.phase is Phase.FAILED
    assert result.tasks["sibling"].phase is Phase.SUCCEEDED
    assert result.tasks["later"].phase is Phase.OMITTED


def test_script_entrypoint_takes_inputs_from_workflow_parameters():
    result = run(script_entrypoint.workflow)

    assert result.tasks["add"].result == "42"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_workflow_parameters_use_defaults_and_overrides(executor):
    assert run(workflow_parameters.workflow, executor=executor).tasks["first"].result == "2"

    result = run(workflow_parameters.workflow, {"start": 5}, executor=executor)

    assert result.parameters == {"start": "5"}
    assert result.tasks["first"].result == "6"


def test_input_parameter_defaults_fill_omitted_arguments():
    result = run(input_parameter_defaults.workflow)

    assert result.tasks["defaulted"].inputs == {"a": "5", "b": "1"}
    assert result.tasks["defaulted"].result == "6"


def test_result_reports_host_python_instead_of_image():
    result = run(script_entrypoint.workflow)

    assert any("declares image 'python:3.10'" in w and "host Python" in w for w in result.warnings)


def test_workdir_keeps_task_files(tmp_path):
    result = run(dag_fan_in.workflow, workdir=tmp_path)

    assert result.run_dir is not None
    assert result.run_dir.parent == tmp_path
    assert {p.name for p in result.run_dir.iterdir()} == {"top", "left", "right", "bottom"}
    assert (result.run_dir / "top" / "script.py").exists()


def test_temporary_run_directory_is_removed():
    assert run(dag_task_results.workflow).run_dir is None


def test_run_does_not_open_network_connections(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the runner opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)

    assert run(dag_task_results.workflow, executor="in-process").succeeded


def test_manifest_input_is_not_mutated():
    manifest = dag_task_results.workflow.to_dict()
    snapshot = repr(manifest)
    run(manifest)

    assert repr(manifest) == snapshot


@pytest.mark.parametrize("executor", EXECUTORS)
def test_runner_scripts_print_their_return_values(executor, tmp_path):
    result = run(runner_script.workflow, executor=executor, workdir=tmp_path)

    assert result.succeeded
    assert result.tasks["first"].result == "6"
    assert result.tasks["second"].result == "12"
    assert result.tasks["second"].inputs == {"a": "6"}
    assert json.loads(result.tasks["summary"].result or "") == {"label": "sum", "total": 18}
    assert result.run_dir is not None
    inputs = json.loads((result.run_dir / "summary" / "inputs.json").read_text())
    assert inputs == [{"name": "label", "value": "sum"}, {"name": "values", "value": "[6, 12]"}]


@pytest.mark.parametrize("executor", EXECUTORS)
def test_runner_script_exception_fails_the_task(executor):
    result = run(runner_script_failure.workflow, executor=executor)

    assert result.phase is Phase.FAILED
    task = result.tasks["raise"]
    assert task.phase is Phase.FAILED
    assert task.exit_code == 1
    assert "RuntimeError: boom" in task.stderr


@pytest.mark.parametrize("executor", EXECUTORS)
def test_nested_dag_runs_once_per_call_with_its_own_inputs(executor):
    result = run(nested_dag.workflow, executor=executor)

    assert result.succeeded
    assert {name: task.result for name, task in result.tasks.items()} == {
        "seed": "2",
        "double": None,
        "double.first": "3",
        "double.second": "4",
        "again": None,
        "again.first": "11",
        "again.second": "12",
    }
    assert result.tasks["double"].inputs == {"x": "2"}
    assert result.tasks["double"].template == "inner"


@pytest.mark.parametrize("executor", EXECUTORS)
def test_nested_steps_and_dag_run_inside_steps(executor):
    result = run(nested_steps.workflow, executor=executor)

    assert result.succeeded
    assert result.tasks["body.again"].result == "4"
    assert result.tasks["side"].inputs == {"value": "5"}
    assert result.tasks["side.only"].result == "6"
    assert result.tasks["finish"].phase is Phase.SUCCEEDED


@pytest.mark.parametrize("executor", EXECUTORS)
def test_nested_failure_applies_fail_fast_per_template(executor):
    result = run(nested_failure.workflow, executor=executor)

    assert result.phase is Phase.FAILED
    assert result.tasks["call.broken"].exit_code == 3
    assert result.tasks["call.after"].phase is Phase.OMITTED
    assert result.tasks["call.sibling"].result == "2"
    assert result.tasks["call"].phase is Phase.FAILED
    assert result.tasks["later"].phase is Phase.OMITTED
    assert [t.name for t in result.failed_tasks] == ["call", "call.broken"]


def test_workdir_nests_task_files_by_call(tmp_path):
    result = run(nested_dag.workflow, workdir=tmp_path)

    assert result.run_dir is not None
    scripts = sorted(path.relative_to(result.run_dir).as_posix() for path in result.run_dir.rglob("script.py"))
    assert scripts == [
        "again/first/script.py",
        "again/second/script.py",
        "double/first/script.py",
        "double/second/script.py",
        "seed/script.py",
    ]


@pytest.mark.parametrize(
    ("executor", "phase"),
    [("in-process", Phase.ERROR), ("subprocess", Phase.FAILED)],
)
def test_argo_continue_on_failed_runs_dag_and_steps_dependents(executor, phase):
    result = run(argo_continue_on.workflow, executor=executor)

    assert result.phase is phase
    assert result.tasks["dag-fail"].phase is Phase.FAILED
    assert result.tasks["dag-after-fail"].phase is Phase.SUCCEEDED
    assert result.tasks["steps-container.step-fail"].phase is Phase.FAILED
    assert result.tasks["steps-container.step-after-fail"].phase is Phase.SUCCEEDED


def test_argo_continue_on_error_runs_dag_and_steps_dependents():
    result = run(argo_continue_on.workflow, executor="in-process")

    assert result.phase is Phase.ERROR
    assert result.tasks["dag-error"].phase is Phase.ERROR
    assert result.tasks["dag-after-error"].phase is Phase.SUCCEEDED
    assert result.tasks["steps-container.step-error"].phase is Phase.ERROR
    assert result.tasks["steps-container.step-after-error"].phase is Phase.SUCCEEDED
