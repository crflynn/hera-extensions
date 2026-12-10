"""Runner behavior with a fake executor, so no task code runs."""

import json
import threading
import time
from concurrent.futures import CancelledError
from itertools import count
from pathlib import Path
from types import SimpleNamespace

import pytest
from fixtures.workflows import argo_retry_backoff
from fixtures.workflows import dag_fail_fast_disabled
from fixtures.workflows import dag_fan_in
from fixtures.workflows import dag_parallel_tasks
from fixtures.workflows import dag_task_failure
from fixtures.workflows import dag_task_results
from fixtures.workflows import hera_complex_deps
from fixtures.workflows import hera_dag_fanout_statuses
from fixtures.workflows import hera_dynamic_dag_fanout
from fixtures.workflows import hera_dynamic_dag_with_sequence
from fixtures.workflows import hera_dynamic_dag_with_sequence_bounds
from fixtures.workflows import hera_dynamic_steps_with_param
from fixtures.workflows import hera_dynamic_steps_with_sequence
from fixtures.workflows import hera_dynamic_steps_with_sequence_bounds
from fixtures.workflows import hera_retry_strategy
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


class OutputExecutor(FakeExecutor):
    """Return explicit stdout for selected producer tasks."""

    def __init__(self, outputs: dict[str, str]):
        super().__init__()
        self.outputs = outputs

    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        outcome = super().run(source, task_dir)
        if task_dir.name not in self.outputs:
            return outcome
        return ProcessOutcome(exit_code=outcome.exit_code, stdout=self.outputs[task_dir.name], stderr=outcome.stderr)


class RetryExecutor(FakeExecutor):
    """Return a deterministic exit-code sequence for one retrying script."""

    def __init__(self, exit_codes: list[int]):
        super().__init__()
        self.retry_exit_codes = iter(exit_codes)

    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        super().run(source, task_dir)
        return ProcessOutcome(exit_code=next(self.retry_exit_codes), stdout="attempt output\n", stderr="")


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


@pytest.mark.parametrize(
    ("exit_codes", "phase"),
    [([1, 0], Phase.SUCCEEDED), ([1, 1], Phase.FAILED)],
)
def test_script_retry_limit_retries_failed_processes_only(exit_codes, phase):
    executor = RetryExecutor(exit_codes)

    result = run(hera_retry_strategy.workflow, executor=executor)

    assert result.tasks["retry-script"].phase is phase
    assert executor.started == ["retry-script", "retry-script"]
    if phase is Phase.SUCCEEDED:
        assert result.tasks["retry-script"].result == "attempt output"


@pytest.mark.parametrize("fixture", [hera_retry_strategy, argo_retry_backoff])
def test_cancel_event_prevents_retrying_a_failed_attempt(fixture):
    cancel_event = threading.Event()

    class CancellingExecutor(RetryExecutor):
        def run(self, source: str, task_dir: Path) -> ProcessOutcome:
            outcome = super().run(source, task_dir)
            cancel_event.set()
            return outcome

    executor = CancellingExecutor([1, 0])
    with pytest.raises(CancelledError):
        run(fixture.workflow, executor=executor, cancel_event=cancel_event)
    assert executor.started == ["retry-script"]


def test_coordinator_interrupt_stops_worker_retry_backoff():
    manifest = argo_retry_backoff.workflow.to_dict()
    spec = manifest["spec"]
    retry_template = next(template for template in spec["templates"] if template.get("name") == "retry-script")
    retry_template["retryStrategy"]["backoff"].update(duration="2s", factor="1", maxDuration="1m")
    spec["entrypoint"] = "main"
    spec["templates"].append(
        {
            "name": "main",
            "dag": {
                "tasks": [
                    {"name": "interrupt", "template": "retry-script"},
                    {"name": "retry", "template": "retry-script"},
                ]
            },
        }
    )
    retry_started = threading.Event()

    class InterruptingExecutor(FakeExecutor):
        def run(self, source: str, task_dir: Path) -> ProcessOutcome:
            self.started.append(task_dir.name)
            if task_dir.name == "retry":
                retry_started.set()
                return ProcessOutcome(exit_code=1, stdout="", stderr="")
            assert retry_started.wait(timeout=1)
            raise KeyboardInterrupt

    executor = InterruptingExecutor()
    started = time.monotonic()
    with pytest.raises(KeyboardInterrupt):
        run(manifest, executor=executor, max_parallel=2)

    assert time.monotonic() - started < 1
    assert executor.started == ["interrupt", "retry"]


def test_script_retry_backoff_uses_exponential_delays_capped_by_argo_limit(monkeypatch):
    delays = []
    monkeypatch.setattr(
        "hera_extensions.local_runner._attempts._wait_for_retry", lambda delay, *_: delays.append(delay)
    )
    executor = RetryExecutor([1, 1, 0])

    result = run(argo_retry_backoff.workflow, executor=executor)

    assert result.succeeded
    assert executor.started == ["retry-script", "retry-script", "retry-script"]
    assert [delay for delay in delays if delay > 0] == pytest.approx([0.001, 0.0015])


def test_script_retry_backoff_max_duration_stops_retrying_before_deadline(monkeypatch):
    delays = []
    monkeypatch.setattr(
        "hera_extensions.local_runner._attempts._wait_for_retry", lambda delay, *_: delays.append(delay)
    )
    manifest = argo_retry_backoff.workflow.to_dict()
    script_template = next(
        template for template in manifest["spec"]["templates"] if template.get("name") == "retry-script"
    )
    script_template["retryStrategy"]["backoff"].update(duration="2s", cap="2s", maxDuration="1s")
    executor = RetryExecutor([1, 0])

    result = run(manifest, executor=executor)

    assert result.tasks["retry-script"].phase is Phase.FAILED
    assert executor.started == ["retry-script"]
    assert not [delay for delay in delays if delay > 0]


@pytest.mark.parametrize("retry_policy", ["Always", "OnError"])
def test_error_retry_policies_retry_executor_errors(retry_policy, monkeypatch):
    delays = []
    monkeypatch.setattr(
        "hera_extensions.local_runner._attempts._wait_for_retry", lambda delay, *_: delays.append(delay)
    )
    manifest = argo_retry_backoff.workflow.to_dict()
    script_template = next(
        template for template in manifest["spec"]["templates"] if template.get("name") == "retry-script"
    )
    script_template["retryStrategy"]["retryPolicy"] = retry_policy

    class ErrorOnceExecutor(FakeExecutor):
        def run(self, source: str, task_dir: Path) -> ProcessOutcome:
            self.started.append(task_dir.name)
            if len(self.started) == 1:
                raise RuntimeError("temporary executor error")
            return ProcessOutcome(exit_code=0, stdout="recovered\n", stderr="")

    executor = ErrorOnceExecutor()
    result = run(manifest, executor=executor)

    assert result.succeeded
    assert executor.started == ["retry-script", "retry-script"]
    assert result.tasks["retry-script"].result == "recovered"


def test_on_error_retry_policy_does_not_retry_failed_processes(monkeypatch):
    delays = []
    monkeypatch.setattr(
        "hera_extensions.local_runner._attempts._wait_for_retry", lambda delay, *_: delays.append(delay)
    )
    manifest = argo_retry_backoff.workflow.to_dict()
    script_template = next(
        template for template in manifest["spec"]["templates"] if template.get("name") == "retry-script"
    )
    script_template["retryStrategy"]["retryPolicy"] = "OnError"
    executor = RetryExecutor([1, 0])

    result = run(manifest, executor=executor)

    assert result.tasks["retry-script"].phase is Phase.FAILED
    assert executor.started == ["retry-script"]
    assert not [delay for delay in delays if delay > 0]


def test_script_retry_limit_does_not_retry_executor_errors():
    class ErrorExecutor(FakeExecutor):
        def run(self, source: str, task_dir: Path) -> ProcessOutcome:
            self.started.append(task_dir.name)
            raise RuntimeError("executor error")

    executor = ErrorExecutor()
    result = run(hera_retry_strategy.workflow, executor=executor)

    assert result.tasks["retry-script"].phase is Phase.ERROR
    assert executor.started == ["retry-script"]


@pytest.mark.parametrize(
    ("workflow_limit", "template_timeout", "attempt_limit", "expected"),
    [
        (1, None, None, 1),
        (None, "500ms", None, 0.5),
        (3, "500ms", 1, 0.5),
        (1, "3s", 2, 1),
        (3, "2s", 1, 1),
    ],
)
def test_script_uses_shortest_applicable_deadline(
    monkeypatch, workflow_limit, template_timeout, attempt_limit, expected
):
    manifest = script_entrypoint.workflow.to_dict()
    spec = manifest["spec"]
    script = spec["templates"][0]
    if workflow_limit is not None:
        spec["activeDeadlineSeconds"] = workflow_limit
    if template_timeout is not None:
        script["timeout"] = template_timeout
    if attempt_limit is not None:
        script["activeDeadlineSeconds"] = attempt_limit
    ticks = count(100_000)
    clock = SimpleNamespace(monotonic=lambda: next(ticks) / 1000)
    monkeypatch.setattr("hera_extensions.local_runner.runner.time", clock)
    monkeypatch.setattr("hera_extensions.local_runner._attempts.time", clock)
    budgets: list[float] = []

    class TimedExecutor(FakeExecutor):
        def run_with_timeout(self, source: str, task_dir: Path, timeout_seconds: float) -> ProcessOutcome:
            budgets.append(timeout_seconds)
            return self.run(source, task_dir)

    result = run(manifest, executor=TimedExecutor())

    assert result.succeeded
    assert budgets == pytest.approx([expected], abs=0.02)


def test_deadline_during_output_collection_fails_without_retrying(monkeypatch):
    manifest = script_entrypoint.workflow.to_dict()
    name = manifest["spec"]["entrypoint"]
    script = manifest["spec"]["templates"][0]
    script.update(
        timeout="2s",
        retryStrategy={"limit": 1, "retryPolicy": "Always"},
        outputs={"parameters": [{"name": "count", "valueFrom": {"path": "count"}}]},
    )
    now = 100.0
    clock = SimpleNamespace(monotonic=lambda: now)
    monkeypatch.setattr("hera_extensions.local_runner.runner.time", clock)
    monkeypatch.setattr("hera_extensions.local_runner._attempts.time", clock)

    class TimedExecutor(FakeExecutor):
        def run_with_timeout(self, source: str, task_dir: Path, timeout_seconds: float) -> ProcessOutcome:
            nonlocal now
            outcome = self.run(source, task_dir)
            task_dir.mkdir()
            (task_dir / "count").write_text("7")
            now += timeout_seconds
            return outcome

    executor = TimedExecutor()
    task = run(manifest, executor=executor).tasks[name]

    assert executor.started == [name]
    assert task.phase is Phase.FAILED and task.exit_code == 0
    assert task.message == "template timeout 2s exceeded"
    assert task.result is None and not task.output_parameters


def test_template_timeout_bounds_attempts_and_backoff_but_not_exit_handler(monkeypatch):
    manifest = script_entrypoint.workflow.to_dict()
    script = manifest["spec"]["templates"][0]
    script.update(
        activeDeadlineSeconds=1,
        timeout="2500ms",
        retryStrategy={"limit": "4", "backoff": {"duration": "100ms", "cap": "100ms"}},
    )
    manifest["spec"]["onExit"] = "notify"
    manifest["spec"]["templates"].append(
        {
            "name": "notify",
            "timeout": "200ms",
            "script": {"image": "python:3.12", "command": ["python"], "source": "print('{{workflow.status}}')"},
        }
    )
    now = 100.0
    budgets: list[tuple[str, float]] = []

    def sleep(seconds: float) -> None:
        nonlocal now
        now += seconds

    clock = SimpleNamespace(monotonic=lambda: now, sleep=sleep)
    monkeypatch.setattr("hera_extensions.local_runner.runner.time", clock)
    monkeypatch.setattr("hera_extensions.local_runner._attempts.time", clock)
    monkeypatch.setattr("hera_extensions.local_runner._attempts._wait_for_retry", lambda delay, *_: sleep(delay))

    class TimingOutExecutor(FakeExecutor):
        def run_with_timeout(self, source: str, task_dir: Path, timeout_seconds: float) -> ProcessOutcome:
            nonlocal now
            budgets.append((task_dir.name, timeout_seconds))
            if task_dir.name == "notify":
                return self.run(source, task_dir)
            now += timeout_seconds
            return ProcessOutcome(exit_code=-1, stdout="", stderr="", timed_out=True)

    result = run(manifest, executor=TimingOutExecutor())

    assert result.phase is Phase.FAILED
    assert result.tasks["add"].message == "template timeout 2.5s exceeded"
    assert result.tasks["onExit.notify"].phase is Phase.SUCCEEDED
    assert [name for name, _ in budgets] == ["add", "add", "add", "notify"]
    assert [seconds for _, seconds in budgets] == pytest.approx([1, 1, 0.3, 0.2])


def test_pending_timeout_refreshes_fail_fast_eligibility():
    manifest = {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {"generateName": "pending-timeout-recovery-"},
        "spec": {
            "entrypoint": "main",
            "templates": [
                {
                    "name": "main",
                    "dag": {
                        "tasks": [
                            {"name": "a-blocker", "template": "blocker"},
                            {"name": "a-timeout", "template": "pending"},
                            {"name": "b-recovery", "template": "pending", "depends": "a-timeout.Failed"},
                            {"name": "z-unrelated", "template": "pending"},
                        ]
                    },
                },
                {
                    "name": "blocker",
                    "script": {"image": "python:3.12", "command": ["python"], "source": "print('blocker')"},
                },
                {
                    "name": "pending",
                    "pendingTimeout": "1ms",
                    "script": {"image": "python:3.12", "command": ["python"], "source": "print('pending')"},
                },
            ],
        },
    }

    result = run(manifest, executor=FakeExecutor(delay=0.03), max_parallel=1)

    assert result.tasks["a-blocker"].phase is Phase.SUCCEEDED
    assert result.tasks["a-timeout"].phase is Phase.FAILED
    assert result.tasks["b-recovery"].phase is Phase.FAILED
    assert result.tasks["z-unrelated"].message is not None
    assert result.tasks["z-unrelated"].message.endswith("(fail-fast)")


@pytest.mark.parametrize("kind", ["dag", "steps", "dynamic-dag", "dynamic-steps"])
def test_pending_timeout_excludes_dependency_wait(kind, monkeypatch):
    now = 0.0
    producer = {"name": "a-producer", "template": "producer"}
    if kind.endswith("steps"):
        consumer = {"name": "b-loop" if kind.startswith("dynamic") else "b-consumer", "template": "pending"}
        if kind.startswith("dynamic"):
            consumer["withParam"] = "{{steps.a-producer.outputs.result}}"
        main = {"name": "main", "steps": [[producer], [consumer]]}
    else:
        consumer = {"name": "b-loop" if kind.startswith("dynamic") else "b-consumer", "template": "pending"}
        consumer["dependencies"] = ["a-producer"]
        if kind.startswith("dynamic"):
            consumer["withParam"] = "{{tasks.a-producer.outputs.result}}"
        main = {"name": "main", "dag": {"tasks": [producer, consumer]}}
    manifest = {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {"generateName": "pending-timeout-dependency-"},
        "spec": {
            "entrypoint": "main",
            "templates": [
                main,
                {
                    "name": "producer",
                    "script": {"image": "python:3.12", "command": ["python"], "source": "print('producer')"},
                },
                {
                    "name": "pending",
                    "pendingTimeout": "1ms",
                    "script": {"image": "python:3.12", "command": ["python"], "source": "print('consumer')"},
                },
            ],
        },
    }
    monkeypatch.setattr("hera_extensions.local_runner.runner.time", SimpleNamespace(monotonic=lambda: now))

    class AdvancingExecutor(FakeExecutor):
        def run(self, source: str, task_dir: Path) -> ProcessOutcome:
            nonlocal now
            self.started.append(task_dir.name)
            if task_dir.name == "a-producer":
                now += 1
                return ProcessOutcome(exit_code=0, stdout='["item"]' + chr(10), stderr="")
            return ProcessOutcome(exit_code=0, stdout="consumed" + chr(10), stderr="")

    result = run(manifest, executor=AdvancingExecutor(), max_parallel=1)
    consumer_name = "b-loop[0]" if kind.startswith("dynamic") else "b-consumer"

    assert result.succeeded
    assert result.tasks[consumer_name].phase is Phase.SUCCEEDED


class ErrorOnFanoutItemsExecutor(FakeExecutor):
    def run(self, source: str, task_dir: Path) -> ProcessOutcome:
        if task_dir.name in {"errored-items[0]", "mixed-items[1]"}:
            raise OSError("executor could not start task")
        return super().run(source, task_dir)


def test_errored_dependency_runs_recovery_task():
    result = run(hera_complex_deps.workflow, executor=ErrorOnTaskExecutor(), max_parallel=1)

    assert result.phase is Phase.ERROR
    assert result.tasks["b"].phase is Phase.ERROR
    assert result.tasks["after-errored"].phase is Phase.SUCCEEDED


def test_missing_result_during_preparation_runs_error_recovery_without_an_attempt():
    manifest = dag_task_results.workflow.to_dict()
    first, second, third = next(
        template["dag"]["tasks"] for template in manifest["spec"]["templates"] if "dag" in template
    )
    second.pop("dependencies", None)
    second["depends"] = f"{first['name']}.Failed"
    third.pop("dependencies", None)
    third["depends"] = f"{second['name']}.Errored"
    third["arguments"]["parameters"][0]["value"] = "1"
    executor = FakeExecutor(exit_codes={"first": 1})

    result = run(manifest, executor=executor, max_parallel=1)

    assert result.phase is Phase.ERROR
    assert result.tasks["second"].phase is Phase.ERROR
    assert result.tasks["second"].message == "TemplateError: unresolved reference {{tasks.first.outputs.result}}"
    assert result.tasks["third"].phase is Phase.SUCCEEDED
    assert executor.started == ["first", "third"]


@pytest.mark.parametrize("dynamic", [False, True], ids=["static", "dynamic"])
@pytest.mark.parametrize("prerequisite", [False, True], ids=["recovery-action", "recovery-prerequisite"])
def test_fail_fast_runs_fanout_items_needed_for_recovery(dynamic, prerequisite):
    loop = {"name": "c-loop", "template": "work", "depends": "a-broken.Failed"}
    arguments = {}
    if dynamic:
        loop["withParam"] = "{{workflow.parameters.items}}"
        arguments = {"parameters": [{"name": "items", "value": "[1, 2]"}]}
    else:
        loop["withItems"] = [1, 2]
    tasks = [{"name": "a-broken", "template": "work"}, loop, {"name": "z-unrelated", "template": "work"}]
    expected = ["a-broken", "c-loop[0]", "c-loop[1]"]
    if prerequisite:
        loop["depends"] = "b-prepare.Succeeded"
        tasks.extend(
            [
                {"name": "b-prepare", "template": "work"},
                {"name": "d-recover", "template": "work", "depends": "a-broken.Failed || c-loop.Succeeded"},
            ]
        )
        expected = ["a-broken", "b-prepare", "c-loop[0]", "c-loop[1]", "d-recover"]
    manifest = {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {"generateName": "fanout-recovery-"},
        "spec": {
            "entrypoint": "main",
            "arguments": arguments,
            "templates": [
                {"name": "main", "dag": {"tasks": tasks}},
                {"name": "work", "script": {"image": "python:3.12", "command": ["python"], "source": "print('ok')"}},
            ],
        },
    }
    executor = FakeExecutor(exit_codes={"a-broken": 1})

    result = run(manifest, executor=executor, max_parallel=1)

    assert result.phase is Phase.FAILED
    assert executor.started == expected
    assert result.tasks["c-loop[0]"].phase is Phase.SUCCEEDED
    assert result.tasks["c-loop[1]"].phase is Phase.SUCCEEDED
    assert result.tasks["z-unrelated"].phase is Phase.OMITTED


@pytest.mark.parametrize("dynamic", [False, True], ids=["static", "dynamic"])
@pytest.mark.parametrize("recover", [False, True], ids=["success-only", "recovery"])
def test_fail_fast_preserves_fanout_dependency_intent(dynamic, recover):
    loop = {"name": "a-loop", "template": "work"}
    arguments = {}
    if dynamic:
        loop["withParam"] = "{{workflow.parameters.items}}"
        arguments = {"parameters": [{"name": "items", "value": "[1, 2]"}]}
    else:
        loop["withItems"] = [1, 2]
    status = "Failed" if recover else "Succeeded"
    tasks = [
        loop,
        {"name": "b-dependent", "template": "work", "depends": f"a-loop.{status}"},
        {"name": "z-unrelated", "template": "work"},
    ]
    manifest = {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {"generateName": "fanout-failure-"},
        "spec": {
            "entrypoint": "main",
            "arguments": arguments,
            "templates": [
                {"name": "main", "dag": {"tasks": tasks}},
                {"name": "work", "script": {"image": "python:3.12", "source": "print('ok')"}},
            ],
        },
    }
    executor = FakeExecutor(exit_codes={"a-loop[0]": 1})

    result = run(manifest, executor=executor, max_parallel=1)

    assert result.phase is Phase.FAILED
    assert result.tasks["a-loop[0]"].phase is Phase.FAILED
    assert result.tasks["a-loop[1]"].phase is (Phase.SUCCEEDED if recover else Phase.OMITTED)
    assert result.tasks["b-dependent"].phase is (Phase.SUCCEEDED if recover else Phase.OMITTED)
    assert result.tasks["z-unrelated"].phase is Phase.OMITTED
    assert executor.started == (["a-loop[0]", "a-loop[1]", "b-dependent"] if recover else ["a-loop[0]"])


def test_dag_fanout_errored_statuses_and_mixed_failure_precedence():
    executor = ErrorOnFanoutItemsExecutor(exit_codes={"mixed-items[0]": 1})
    result = run(hera_dag_fanout_statuses.workflow, executor=executor, max_parallel=1)

    assert result.tasks["errored-items[0]"].phase is Phase.ERROR
    assert result.tasks["errored"].phase is Phase.SUCCEEDED
    assert result.tasks["mixed-items[0]"].phase is Phase.FAILED
    assert result.tasks["mixed-items[1]"].phase is Phase.ERROR
    assert result.tasks["mixed-errored"].phase is Phase.SUCCEEDED
    assert result.tasks["mixed-failed"].phase is Phase.OMITTED


@pytest.mark.parametrize(
    ("output", "message"),
    [
        ("not-json", "not valid JSON"),
        (json.dumps([0] * 10_001), "cannot contain more than 10,000 items"),
    ],
)
def test_dynamic_with_param_rejects_invalid_or_oversized_results(output, message):
    executor = OutputExecutor({"generate": output, "generate-all-fail": "[]"})

    result = run(hera_dynamic_dag_fanout.workflow, executor=executor, max_parallel=1)

    task = result.tasks["consume"]
    assert task.phase is Phase.ERROR
    assert task.message is not None
    assert message in task.message
    assert not any(name.startswith("consume[") for name in result.tasks)


def test_dynamic_with_param_empty_result_succeeds_without_matching_item_statuses():
    executor = OutputExecutor({"generate": "[]", "generate-all-fail": "[]"})

    result = run(hera_dynamic_dag_fanout.workflow, executor=executor, max_parallel=1)

    assert result.succeeded
    assert result.tasks["consume"].phase is Phase.SUCCEEDED
    assert result.tasks["all-fail"].phase is Phase.SUCCEEDED
    assert result.tasks["after-any-succeeded"].phase is Phase.OMITTED
    assert result.tasks["after-all-failed"].phase is Phase.OMITTED


@pytest.mark.parametrize(
    ("output", "message"),
    [
        ("not-an-integer", "non-negative 64-bit integers"),
        ("10001", "dynamic withSequence cannot expand more than 10,000 items"),
    ],
)
def test_dynamic_sequence_rejects_invalid_or_oversized_counts(output, message):
    executor = OutputExecutor({"t1": output})

    result = run(hera_dynamic_dag_with_sequence.workflow, executor=executor, max_parallel=1)

    task = result.tasks["t2"]
    assert task.phase is Phase.ERROR
    assert task.message is not None
    assert message in task.message
    assert not any(name.startswith("t2[") for name in result.tasks)


def test_dynamic_sequence_zero_count_succeeds_without_items():
    result = run(
        hera_dynamic_dag_with_sequence.workflow,
        executor=OutputExecutor({"t1": "0"}),
        max_parallel=1,
    )

    assert result.succeeded
    assert result.tasks["t2"].phase is Phase.SUCCEEDED
    assert not any(name.startswith("t2[") for name in result.tasks)
    assert result.tasks["finish"].result == "finish-out"


def test_dynamic_sequence_bounds_reject_non_integer_results():
    result = run(
        hera_dynamic_dag_with_sequence_bounds.workflow,
        executor=OutputExecutor({"t1": "not-an-integer"}),
        max_parallel=1,
    )

    errors = [result.tasks[name] for name in ("start-range", "end-range") if result.tasks[name].phase is Phase.ERROR]
    assert errors
    assert all(task.message is not None for task in errors)
    assert all("non-negative 64-bit integers" in task.message for task in errors if task.message is not None)


def test_dynamic_sequence_end_respects_fanout_limit():
    result = run(
        hera_dynamic_dag_with_sequence_bounds.workflow,
        executor=OutputExecutor({"t1": "10000"}),
        max_parallel=1,
    )

    task = result.tasks["end-range"]
    assert task.phase is Phase.ERROR
    assert task.message is not None
    assert "dynamic withSequence cannot expand more than 10,000 items" in task.message
    assert not any(name.startswith("end-range[") for name in result.tasks)


@pytest.mark.parametrize(
    ("output", "message"),
    [
        ("not-an-integer", "non-negative 64-bit integers"),
        ("10001", "dynamic withSequence cannot expand more than 10,000 items"),
    ],
)
def test_steps_with_dynamic_sequence_rejects_invalid_or_oversized_counts(output, message):
    result = run(
        hera_dynamic_steps_with_sequence.workflow,
        executor=OutputExecutor({"t1": output}),
        max_parallel=1,
    )

    task = result.tasks["t2"]
    assert task.phase is Phase.ERROR
    assert task.message is not None
    assert message in task.message
    assert not any(name.startswith("t2[") for name in result.tasks)


def test_steps_with_dynamic_sequence_zero_count_runs_next_group():
    result = run(
        hera_dynamic_steps_with_sequence.workflow,
        executor=OutputExecutor({"t1": "0", "format-source": "item-%02d"}),
        max_parallel=1,
    )

    assert result.succeeded
    assert result.tasks["t2"].phase is Phase.SUCCEEDED
    assert result.tasks["finish"].result == "finish-out"


@pytest.mark.parametrize(
    ("source", "output", "task_name"),
    [("t1", "not-an-integer", "start-range"), ("t2", "not-an-integer", "end-range")],
)
def test_steps_with_dynamic_sequence_bounds_reject_non_integer_results(source, output, task_name):
    result = run(
        hera_dynamic_steps_with_sequence_bounds.workflow,
        executor=OutputExecutor({"t1": "2", source: output}),
        max_parallel=1,
    )

    task = result.tasks[task_name]
    assert task.phase is Phase.ERROR
    assert task.message is not None
    assert "non-negative 64-bit integers" in task.message


def test_steps_with_dynamic_sequence_end_respects_fanout_limit():
    result = run(
        hera_dynamic_steps_with_sequence_bounds.workflow,
        executor=OutputExecutor({"t1": "2", "t2": "10000"}),
        max_parallel=1,
    )

    task = result.tasks["end-range"]
    assert task.phase is Phase.ERROR
    assert task.message is not None
    assert "dynamic withSequence cannot expand more than 10,000 items" in task.message
    assert not any(name.startswith("end-range[") for name in result.tasks)


@pytest.mark.parametrize(
    ("output", "message"),
    [
        ("not-json", "withParam result is not valid JSON"),
        ('[{"message": null}]', "withParam result must be a JSON array"),
    ],
)
def test_steps_with_dynamic_with_param_rejects_invalid_results(output, message):
    result = run(
        hera_dynamic_steps_with_param.workflow,
        executor=OutputExecutor({"generate": output}),
        max_parallel=1,
    )

    task = result.tasks["consume"]
    assert task.phase is Phase.ERROR
    assert task.message is not None
    assert message in task.message
    assert not any(name.startswith("consume[") for name in result.tasks)


def test_steps_with_dynamic_with_param_empty_array_runs_next_group():
    result = run(
        hera_dynamic_steps_with_param.workflow,
        executor=OutputExecutor({"generate": "[]"}),
        max_parallel=1,
    )

    assert result.succeeded
    assert result.tasks["consume"].phase is Phase.SUCCEEDED
    assert result.tasks["finish"].result == "finish-out"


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


def test_nested_failure_runs_recovery_before_finishing_the_parent_scope():
    manifest = {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {"generateName": "nested-recovery-"},
        "spec": {
            "entrypoint": "main",
            "templates": [
                {"name": "main", "dag": {"tasks": [{"name": "outer", "template": "outer-dag"}]}},
                {
                    "name": "outer-dag",
                    "dag": {
                        "tasks": [
                            {"name": "inner", "template": "inner-dag"},
                            {"name": "recover", "template": "work", "depends": "inner.Failed"},
                            {"name": "unrelated", "template": "work", "depends": "recover.Succeeded"},
                        ]
                    },
                },
                {"name": "inner-dag", "dag": {"tasks": [{"name": "broken", "template": "work"}]}},
                {"name": "work", "script": {"image": "python:3.12", "command": ["python"], "source": "print('ok')"}},
            ],
        },
    }
    executor = FakeExecutor(exit_codes={"broken": 1})

    result = run(manifest, executor=executor, max_parallel=1)

    assert result.phase is Phase.FAILED
    assert executor.started == ["broken", "recover"]
    assert result.tasks["outer"].phase is Phase.FAILED
    assert result.tasks["outer.recover"].phase is Phase.SUCCEEDED
    assert result.tasks["outer.unrelated"].phase is Phase.OMITTED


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
    assert result.phase is Phase.ERROR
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


def test_cancel_event_cancels_executor_and_stops_scheduling():
    cancel_event = threading.Event()
    release = threading.Event()

    class BlockingExecutor(FakeExecutor):
        def run(self, source: str, task_dir: Path) -> ProcessOutcome:
            self.started.append(task_dir.name)
            cancel_event.set()
            if not release.wait(timeout=3):
                pytest.fail("executor cancellation did not release the active task")
            return ProcessOutcome(exit_code=0, stdout="", stderr="")

        def cancel(self) -> None:
            super().cancel()
            release.set()

    executor = BlockingExecutor()
    with pytest.raises(CancelledError, match="workflow run cancelled"):
        run(dag_parallel_tasks.workflow, executor=executor, max_parallel=1, cancel_event=cancel_event)
    assert executor.cancelled
    assert len(executor.started) == 1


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


def test_run_ignores_lifecycle_hooks_by_default(caplog):
    manifest = dag_task_results.workflow.to_dict()
    manifest["spec"]["hooks"] = {"exit": {"template": "main"}}
    result = run(manifest, executor="in-process")

    assert result.phase is Phase.SUCCEEDED
    assert set(result.tasks) == {"first", "second", "third"}
    assert "lifecycle hooks are ignored" in caplog.text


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
