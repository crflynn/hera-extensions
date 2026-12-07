"""Runner behavior with a fake executor, so no task code runs."""

import threading
import time
from pathlib import Path

import pytest
from fixtures.workflows import dag_fail_fast_disabled
from fixtures.workflows import dag_fan_in
from fixtures.workflows import dag_parallel_tasks
from fixtures.workflows import dag_task_failure
from fixtures.workflows import dag_task_results
from fixtures.workflows import hera_complex_deps
from fixtures.workflows import hera_dag_fanout_statuses
from fixtures.workflows import inline_script_return
from fixtures.workflows import nested_dag
from fixtures.workflows import nested_failure
from fixtures.workflows import script_entrypoint
from fixtures.workflows import steps_failure
from fixtures.workflows import unsupported_with_items
from fixtures.workflows import workflow_parameters

from hera_extensions.local_runner import Phase
from hera_extensions.local_runner import UnsupportedWorkflowError
from hera_extensions.local_runner import WorkflowArgumentError
from hera_extensions.local_runner import run
from hera_extensions.local_runner import validate
from hera_extensions.local_runner.executors.base import ProcessOutcome


class FakeExecutor:
    """Return a fixed outcome per task and record start order and peak concurrency."""

    def __init__(self, exit_codes: dict[str, int] | None = None, delay: float = 0.0, max_parallel: int | None = None):
        self.exit_codes = exit_codes or {}
        self.delay = delay
        self.max_parallel = max_parallel
        self.started: list[str] = []
        self.sources: dict[str, str] = {}
        self.dirs: list[Path] = []
        self.sources_in_order: list[str] = []
        self.cancelled = False
        self._lock = threading.Lock()
        self._active = 0
        self.peak = 0

    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        name = task_dir.name
        with self._lock:
            self.started.append(name)
            self.sources[name] = source
            self.dirs.append(task_dir)
            self.sources_in_order.append(source)
            self._active += 1
            self.peak = max(self.peak, self._active)
        time.sleep(self.delay)
        with self._lock:
            self._active -= 1
        code = self.exit_codes.get(name, 0)
        return ProcessOutcome(exit_code=code, stdout=f"{name}-out\n", stderr="")

    def cancel(self) -> None:
        self.cancelled = True

    def sources_by_dir(self, suffix: str) -> str:
        """Return the source of the task whose directory ends with `suffix`, such as `outer/inner`."""
        (source,) = [self.sources_in_order[i] for i, path in enumerate(self.dirs) if path.as_posix().endswith(suffix)]
        return source


def test_dependencies_start_after_prerequisites():
    fake = FakeExecutor()
    result = run(dag_fan_in.workflow, executor=fake)

    assert result.succeeded
    assert fake.started[0] == "top"
    assert fake.started[-1] == "bottom"


def test_results_are_substituted_into_dependent_sources():
    fake = FakeExecutor()
    run(dag_task_results.workflow, executor=fake)

    assert "first-out" in fake.sources["second"]
    assert "{{" not in fake.sources["second"]


def test_concurrency_stays_within_the_limit():
    fake = FakeExecutor(delay=0.05)
    result = run(dag_parallel_tasks.workflow, {"log_dir": "/unused"}, executor=fake, max_parallel=2)

    assert result.succeeded
    assert fake.peak == 2


def test_executor_limit_overrides_max_parallel():
    fake = FakeExecutor(delay=0.02, max_parallel=1)
    run(dag_parallel_tasks.workflow, {"log_dir": "/unused"}, executor=fake, max_parallel=4)

    assert fake.peak == 1


def test_dag_failure_stops_scheduling_new_tasks():
    fake = FakeExecutor(exit_codes={"broken": 1})
    result = run(dag_task_failure.workflow, executor=fake)

    assert result.phase is Phase.FAILED
    assert result.tasks["broken"].phase is Phase.FAILED
    assert result.tasks["broken"].result is None
    assert result.tasks["after"].phase is Phase.OMITTED
    assert "after" not in fake.started


class ErrorOnTaskExecutor(FakeExecutor):
    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        if task_dir.name == "b":
            raise RuntimeError("executor could not start task")
        return super().run(source, task_dir)


class ErrorOnFanoutItemsExecutor(FakeExecutor):
    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        if task_dir.name in {"errored-items[0]", "mixed-items[1]"}:
            raise OSError("executor could not start task")
        return super().run(source, task_dir)


def test_errored_dependency_runs_recovery_task():
    result = run(hera_complex_deps.workflow, executor=ErrorOnTaskExecutor(), max_parallel=1)

    assert result.phase is Phase.FAILED
    assert result.tasks["b"].phase is Phase.ERROR
    assert result.tasks["after-errored"].phase is Phase.SUCCEEDED


def test_dag_fanout_errored_statuses_and_mixed_failure_precedence():
    executor = ErrorOnFanoutItemsExecutor(exit_codes={"mixed-items[0]": 1})
    result = run(hera_dag_fanout_statuses.workflow, executor=executor, max_parallel=1)

    assert result.tasks["errored-items[0]"].phase is Phase.ERROR
    assert result.tasks["errored"].phase is Phase.SUCCEEDED
    assert result.tasks["mixed-items[0]"].phase is Phase.FAILED
    assert result.tasks["mixed-items[1]"].phase is Phase.ERROR
    assert result.tasks["mixed-errored"].phase is Phase.SUCCEEDED
    assert result.tasks["mixed-failed"].phase is Phase.OMITTED


def test_steps_failure_finishes_the_group_and_omits_later_groups():
    fake = FakeExecutor(exit_codes={"bad": 1})
    result = run(steps_failure.workflow, executor=fake)

    assert result.tasks["sibling"].phase is Phase.SUCCEEDED
    assert result.tasks["later"].phase is Phase.OMITTED


def test_nested_template_failure_fails_the_calling_task():
    fake = FakeExecutor(exit_codes={"broken": 1})
    result = run(nested_failure.workflow, executor=fake)

    assert result.phase is Phase.FAILED
    assert list(result.tasks) == ["call", "call.broken", "call.after", "call.sibling", "later"]
    assert result.tasks["call"].phase is Phase.FAILED
    assert result.tasks["call"].message == "child tasks did not succeed: after, broken"
    assert result.tasks["call.sibling"].phase is Phase.SUCCEEDED
    assert result.tasks["later"].phase is Phase.OMITTED
    assert sorted(fake.started) == ["broken", "sibling"]


def test_nested_template_tasks_run_in_their_own_directories():
    fake = FakeExecutor()
    result = run(nested_dag.workflow, executor=fake)

    assert result.succeeded
    run_dir = next(path.parent for path in fake.dirs if path.name == "seed")
    paths = sorted(path.relative_to(run_dir).as_posix() for path in fake.dirs)
    assert paths == ["again/first", "again/second", "double/first", "double/second", "seed"]
    assert "seed-out" in fake.sources_by_dir("double/first")


def test_concurrency_limit_covers_tasks_in_nested_templates():
    fake = FakeExecutor(delay=0.05)
    run(nested_dag.workflow, executor=fake, max_parallel=1)

    assert fake.peak == 1


def test_executor_error_is_reported_as_error_phase():
    class BrokenExecutor(FakeExecutor):
        def run(self, source: str, task_dir: Path) -> ProcessOutcome:
            raise OSError("cannot start")

    result = run(script_entrypoint.workflow, executor=BrokenExecutor())

    assert result.tasks["add"].phase is Phase.ERROR
    assert "cannot start" in (result.tasks["add"].message or "")
    assert not result.succeeded


def test_interrupt_cancels_the_executor():
    class InterruptingExecutor(FakeExecutor):
        def run(self, source: str, task_dir: Path) -> ProcessOutcome:
            raise KeyboardInterrupt

    fake = InterruptingExecutor()
    try:
        run(script_entrypoint.workflow, executor=fake)
    except KeyboardInterrupt:
        pass
    assert fake.cancelled


def test_unsupported_workflow_raises_before_any_task_runs():
    fake = FakeExecutor()

    with pytest.raises(UnsupportedWorkflowError) as raised:
        run(unsupported_with_items.workflow, executor=fake)

    assert raised.value.issues
    assert fake.started == []


def test_fail_fast_disabled_keeps_starting_independent_tasks():
    fake = FakeExecutor(exit_codes={"broken": 1})
    result = run(dag_fail_fast_disabled.workflow, executor=fake, max_parallel=1)

    assert fake.started == ["broken", "independent"]
    assert result.tasks["independent"].phase is Phase.SUCCEEDED
    assert result.phase is Phase.FAILED


def test_unknown_and_missing_workflow_parameters_are_rejected():
    with pytest.raises(WorkflowArgumentError, match="unknown"):
        run(workflow_parameters.workflow, {"nope": 1})
    manifest = workflow_parameters.workflow.to_dict()
    del manifest["spec"]["arguments"]["parameters"][0]["value"]
    with pytest.raises(WorkflowArgumentError, match="missing"):
        run(manifest)


def test_validate_returns_issues_without_running():
    assert validate(dag_task_results.workflow) == []
    assert validate(inline_script_return.workflow)


def test_max_parallel_must_be_positive():
    with pytest.raises(ValueError, match="max_parallel"):
        run(dag_task_results.workflow, max_parallel=0)


def test_unknown_executor_name_is_rejected():
    with pytest.raises(ValueError, match="unknown executor"):
        run(dag_task_results.workflow, executor="threads")  # ty: ignore[invalid-argument-type]


class StdoutExecutor:
    """Succeed every task and print the given stdout."""

    max_parallel = None

    def __init__(self, stdout: str):
        self.stdout = stdout

    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        return ProcessOutcome(exit_code=0, stdout=self.stdout, stderr="")

    def cancel(self) -> None:
        pass


@pytest.mark.parametrize(
    ("stdout", "expected"),
    [
        ("42\n", "42"),
        ("42\n\n", "42\n"),
        ("  42  \n", "  42  "),
        ("42\r\n", "42\r"),
        ("42", "42"),
        ("", ""),
    ],
)
def test_result_removes_exactly_one_trailing_newline(stdout: str, expected: str):
    result = run(script_entrypoint.workflow, executor=StdoutExecutor(stdout))

    assert result.tasks["add"].result == expected


def test_result_keeps_only_the_last_256_kb():
    limit = 256 * 1024
    result = run(script_entrypoint.workflow, executor=StdoutExecutor("a" * 10 + "b" * limit + "\n"))

    assert result.tasks["add"].result == "b" * limit
