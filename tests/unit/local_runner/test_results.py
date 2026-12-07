import pytest
from pydantic import ValidationError

from hera_extensions.local_runner.results import Phase
from hera_extensions.local_runner.results import TaskResult
from hera_extensions.local_runner.results import WorkflowResult


def task(name: str, phase: Phase) -> TaskResult:
    return TaskResult(name=name, template="t", phase=phase)


def test_workflow_result_reports_failed_and_errored_tasks():
    result = WorkflowResult(
        phase=Phase.FAILED,
        entrypoint="main",
        parameters={},
        tasks={
            "ok": task("ok", Phase.SUCCEEDED),
            "bad": task("bad", Phase.FAILED),
            "broken": task("broken", Phase.ERROR),
            "skipped": task("skipped", Phase.SKIPPED),
            "omitted": task("omitted", Phase.OMITTED),
        },
    )

    assert not result.succeeded
    assert [t.name for t in result.failed_tasks] == ["bad", "broken"]


def test_results_are_immutable():
    result = task("ok", Phase.SUCCEEDED)

    with pytest.raises(ValidationError):
        result.phase = Phase.FAILED  # ty: ignore[invalid-assignment]
