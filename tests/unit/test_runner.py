"""Runner behavior with a fake executor, so no task code runs."""

import threading
import time
from pathlib import Path

import pytest
from fixtures import workflows

from hera_local_runner import Phase
from hera_local_runner import UnsupportedWorkflowError
from hera_local_runner import WorkflowArgumentError
from hera_local_runner import run
from hera_local_runner import validate
from hera_local_runner.executors.base import ProcessOutcome


class FakeExecutor:
    """Return a fixed outcome per task and record start order and peak concurrency."""

    def __init__(self, exit_codes: dict[str, int] | None = None, delay: float = 0.0, max_parallel: int | None = None):
        self.exit_codes = exit_codes or {}
        self.delay = delay
        self.max_parallel = max_parallel
        self.started: list[str] = []
        self.sources: dict[str, str] = {}
        self.cancelled = False
        self._lock = threading.Lock()
        self._active = 0
        self.peak = 0

    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        name = task_dir.name
        with self._lock:
            self.started.append(name)
            self.sources[name] = source
            self._active += 1
            self.peak = max(self.peak, self._active)
        time.sleep(self.delay)
        with self._lock:
            self._active -= 1
        code = self.exit_codes.get(name, 0)
        return ProcessOutcome(exit_code=code, stdout=f"{name}-out\n", stderr="")

    def cancel(self) -> None:
        self.cancelled = True


def test_dependencies_start_after_prerequisites():
    fake = FakeExecutor()
    result = run(workflows.diamond, executor=fake)

    assert result.succeeded
    assert fake.started[0] == "top"
    assert fake.started[-1] == "bottom"


def test_results_are_substituted_into_dependent_sources():
    fake = FakeExecutor()
    run(workflows.linear, executor=fake)

    assert "first-out" in fake.sources["second"]
    assert "{{" not in fake.sources["second"]


def test_concurrency_stays_within_the_limit():
    fake = FakeExecutor(delay=0.05)
    result = run(workflows.parallel, {"log_dir": "/unused"}, executor=fake, max_parallel=2)

    assert result.succeeded
    assert fake.peak == 2


def test_executor_limit_overrides_max_parallel():
    fake = FakeExecutor(delay=0.02, max_parallel=1)
    run(workflows.parallel, {"log_dir": "/unused"}, executor=fake, max_parallel=4)

    assert fake.peak == 1


def test_dag_failure_stops_scheduling_new_tasks():
    fake = FakeExecutor(exit_codes={"broken": 1})
    result = run(workflows.failing, executor=fake)

    assert result.phase is Phase.FAILED
    assert result.tasks["broken"].phase is Phase.FAILED
    assert result.tasks["broken"].result is None
    assert result.tasks["after"].phase is Phase.OMITTED
    assert "after" not in fake.started


def test_steps_failure_finishes_the_group_and_omits_later_groups():
    fake = FakeExecutor(exit_codes={"bad": 1})
    result = run(workflows.steps_failing, executor=fake)

    assert result.tasks["sibling"].phase is Phase.SUCCEEDED
    assert result.tasks["later"].phase is Phase.OMITTED


def test_executor_error_is_reported_as_error_phase():
    class BrokenExecutor(FakeExecutor):
        def run(self, source: str, task_dir: Path) -> ProcessOutcome:
            raise OSError("cannot start")

    result = run(workflows.script_entry, executor=BrokenExecutor())

    assert result.tasks["add"].phase is Phase.ERROR
    assert "cannot start" in (result.tasks["add"].message or "")
    assert not result.succeeded


def test_interrupt_cancels_the_executor():
    class InterruptingExecutor(FakeExecutor):
        def run(self, source: str, task_dir: Path) -> ProcessOutcome:
            raise KeyboardInterrupt

    fake = InterruptingExecutor()
    try:
        run(workflows.script_entry, executor=fake)
    except KeyboardInterrupt:
        pass
    assert fake.cancelled


def test_unsupported_features_are_reported_by_location():
    with pytest.raises(UnsupportedWorkflowError) as raised:
        run(workflows.unsupported)

    locations = [issue.location for issue in raised.value.issues]
    assert "spec.templates[main].dag.tasks[looped].withItems" in locations
    assert "spec.templates[main].dag.tasks[conditional].when" in locations
    assert "spec.templates[echo].container" in locations


def test_unknown_and_missing_workflow_parameters_are_rejected():
    with pytest.raises(WorkflowArgumentError, match="unknown"):
        run(workflows.linear, {"nope": 1})
    manifest = workflows.linear.to_dict()
    del manifest["spec"]["arguments"]["parameters"][0]["value"]
    with pytest.raises(WorkflowArgumentError, match="missing"):
        run(manifest)


def test_validate_returns_issues_without_running():
    assert validate(workflows.linear) == []
    assert validate(workflows.returns)


def test_max_parallel_must_be_positive():
    with pytest.raises(ValueError, match="max_parallel"):
        run(workflows.linear, max_parallel=0)


def test_unknown_executor_name_is_rejected():
    with pytest.raises(ValueError, match="unknown executor"):
        run(workflows.linear, executor="threads")  # ty: ignore[invalid-argument-type]
