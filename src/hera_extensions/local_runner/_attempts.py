"""Execute a prepared script invocation and capture its task result."""

from __future__ import annotations

import time
from concurrent.futures import CancelledError
from dataclasses import dataclass
from pathlib import Path
from threading import Event

from hera_extensions.local_runner._workspace import DownloadArtifact
from hera_extensions.local_runner._workspace import RunWorkspace
from hera_extensions.local_runner._workspace import WorkspaceError
from hera_extensions.local_runner.artifacts import ArtifactResult
from hera_extensions.local_runner.executors import Executor
from hera_extensions.local_runner.executors._docker import DockerRuntime
from hera_extensions.local_runner.results import Phase
from hera_extensions.local_runner.results import TaskResult
from hera_extensions.local_runner.spec import ArtifactSpec
from hera_extensions.local_runner.spec import ContainerTemplate
from hera_extensions.local_runner.spec import RetryBackoff
from hera_extensions.local_runner.spec import ScriptTemplate
from hera_extensions.logging import logger

_MAX_RESULT_BYTES = 256 * 1024


@dataclass(frozen=True, slots=True)
class TaskInvocation:
    name: str
    template: ScriptTemplate | ContainerTemplate
    program: str | tuple[str, ...]
    inputs: dict[str, str]  # Prepared by the scheduler and not changed after submission.
    task_dir: Path
    workspace: RunWorkspace
    artifact_inputs: tuple[tuple[ArtifactSpec, Path, str], ...]
    started: float
    workflow_deadline: float | None
    workflow_active_deadline_seconds: int | None


def raise_if_cancelled(cancel_event: Event | None, stop_event: Event | None = None) -> None:
    if (cancel_event is not None and cancel_event.is_set()) or (stop_event is not None and stop_event.is_set()):
        raise CancelledError("workflow run cancelled")


def _wait_for_retry(delay: float, cancel_event: Event | None, stop_event: Event | None) -> None:
    deadline = time.monotonic() + delay
    while True:
        raise_if_cancelled(cancel_event, stop_event)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        if cancel_event is not None and stop_event is not None:
            cancel_event.wait(min(remaining, 0.05))
        elif cancel_event is not None:
            cancel_event.wait(remaining)
        elif stop_event is not None:
            stop_event.wait(remaining)
        else:
            time.sleep(remaining)


class _OutputDeadlineExceeded(Exception):
    pass


def run_attempts(
    task: TaskInvocation,
    executor: Executor,
    cancel_event: Event | None,
    stop_event: Event | None = None,
    *,
    docker: DockerRuntime | None = None,
) -> TaskResult:
    template = task.template
    try:
        shared_deadline = task.workflow_deadline
        deadline_label = None
        if shared_deadline is not None:
            deadline_label = f"workflow activeDeadlineSeconds {task.workflow_active_deadline_seconds}"
        # The template timeout spans attempts and backoff; activeDeadlineSeconds is per attempt.
        if template.timeout_seconds is not None:
            template_deadline = task.started + template.timeout_seconds
            if shared_deadline is None or template_deadline < shared_deadline:
                shared_deadline = template_deadline
                deadline_label = f"template timeout {template.timeout_seconds:g}s"

        def check_output_io() -> None:
            raise_if_cancelled(cancel_event, stop_event)
            if shared_deadline is not None and time.monotonic() >= shared_deadline:
                raise _OutputDeadlineExceeded(f"{deadline_label} exceeded")

        artifacts: tuple[ArtifactResult, ...] = ()
        output_parameters: dict[str, str] = {}
        collection_failure: tuple[Phase, str] | None = None

        def collect_outputs(download: DownloadArtifact | None = None) -> None:
            nonlocal artifacts, output_parameters, collection_failure
            try:
                parameters = (
                    task.workspace.read_parameters(task.task_dir, template.output_parameters, check_output_io)
                    if template.output_parameters
                    else None
                )
                if template.output_artifacts:
                    artifacts = task.workspace.publish(
                        task.task_dir, template.output_artifacts, check_output_io, download=download
                    )
                if parameters is not None:
                    output_parameters = parameters
            except _OutputDeadlineExceeded as error:
                collection_failure = Phase.FAILED, str(error)
            except WorkspaceError as error:
                raise_if_cancelled(cancel_event, stop_event)
                collection_failure = Phase.ERROR, str(error)

        # Absolute artifacts must be collected while the stopped container still exists.
        collect_in_container = (
            collect_outputs if any(output.path.startswith("/") for output in template.output_artifacts) else None
        )

        run_with_timeout = None
        if isinstance(template, ContainerTemplate):
            task.workspace.prepare_container_task(task.task_dir)
        elif template.active_deadline_seconds is not None or shared_deadline is not None:
            run_with_timeout = getattr(executor, "run_with_timeout", None)
            if not callable(run_with_timeout):
                raise RuntimeError(
                    "executor does not support activeDeadlineSeconds or template timeout; use SubprocessExecutor"
                )
        file_inputs = (
            task.workspace.materialize(task.task_dir, task.artifact_inputs, check_output_io)
            if task.artifact_inputs
            else ()
        )
        retry_started = time.monotonic()
        outcome = None
        shared_deadline_limited = False
        shared_deadline_expired = False
        for attempt in range(template.retry_limit + 1):
            raise_if_cancelled(cancel_event, stop_event)
            if attempt:
                if template.output_artifacts:
                    task.workspace.clear_outputs(task.task_dir, template.output_artifacts, check_output_io)
                if template.output_parameters:
                    task.workspace.clear_outputs(
                        task.task_dir, template.output_parameters, check_output_io, kind="parameter"
                    )
            attempt_timeout_seconds: float | None = template.active_deadline_seconds
            shared_deadline_limited = False
            if shared_deadline is not None:
                remaining_seconds = shared_deadline - time.monotonic()
                if remaining_seconds <= 0:
                    shared_deadline_expired = True
                    break
                if attempt_timeout_seconds is None or remaining_seconds <= attempt_timeout_seconds:
                    attempt_timeout_seconds = remaining_seconds
                    shared_deadline_limited = True
            retry_error = None
            collection_failure = None
            try:
                if isinstance(template, ContainerTemplate):
                    assert docker is not None and isinstance(task.program, tuple)
                    outcome = docker.run(
                        template.image,
                        task.program,
                        task.task_dir,
                        timeout_seconds=attempt_timeout_seconds,
                        cancel_event=cancel_event,
                        stop_event=stop_event,
                        file_inputs=file_inputs,
                        collect_outputs=collect_in_container,
                    )
                else:
                    assert isinstance(task.program, str)
                    if attempt_timeout_seconds is None:
                        outcome = executor.run(task.program, task.task_dir)
                    else:
                        assert callable(run_with_timeout)
                        outcome = run_with_timeout(task.program, task.task_dir, attempt_timeout_seconds)
                if outcome.exit_code == 0 and not outcome.timed_out and collect_in_container is None:
                    collect_outputs()
            except Exception as error:
                retry_error = error
                if template.retry_policy not in {"Always", "OnError"} or attempt == template.retry_limit:
                    raise
            else:
                if outcome.exit_code != 0 or outcome.timed_out:
                    retry_policy = "OnFailure"
                elif collection_failure is not None and collection_failure[0] is Phase.ERROR:
                    retry_policy = "OnError"
                else:
                    # Success or the shared deadline expired during output collection.
                    break
                if (
                    attempt == template.retry_limit
                    or template.retry_policy not in ("Always", retry_policy)
                    or (outcome.timed_out and shared_deadline_limited)
                ):
                    break
            backoff = template.retry_backoff
            if backoff is None:
                continue
            delay = _retry_backoff_delay(backoff, attempt + 1)
            if (
                backoff.max_duration_seconds is not None
                and time.monotonic() - retry_started + delay >= backoff.max_duration_seconds
            ):
                if retry_error is not None:
                    raise retry_error
                break
            if shared_deadline is not None:
                delay = min(delay, max(0.0, shared_deadline - time.monotonic()))
            if delay > 0:
                _wait_for_retry(delay, cancel_event, stop_event)
        if outcome is None:
            return TaskResult(
                name=task.name,
                template=template.name,
                phase=Phase.FAILED,
                inputs=task.inputs,
                message=f"{deadline_label} expired before task start",
                duration_seconds=time.monotonic() - task.started,
            )
    except _OutputDeadlineExceeded as error:
        return TaskResult(
            name=task.name,
            template=template.name,
            phase=Phase.FAILED,
            inputs=task.inputs,
            message=str(error),
            duration_seconds=time.monotonic() - task.started,
        )
    except Exception as error:  # an internal error, not a task failure
        raise_if_cancelled(cancel_event, stop_event)
        logger.exception("task %r could not run", task.name)
        return TaskResult(
            name=task.name,
            template=template.name,
            phase=Phase.ERROR,
            message=f"{type(error).__name__}: {error}",
            duration_seconds=time.monotonic() - task.started,
        )
    command_succeeded = outcome.exit_code == 0 and not outcome.timed_out
    phase = Phase.SUCCEEDED if command_succeeded else Phase.FAILED
    if shared_deadline_expired:
        phase, message = Phase.FAILED, f"{deadline_label} expired before retry"
    elif outcome.timed_out and shared_deadline_limited:
        message = f"{deadline_label} exceeded"
    elif outcome.timed_out:
        message = f"activeDeadlineSeconds {template.active_deadline_seconds} exceeded"
    elif collection_failure is not None:
        phase, message = collection_failure
    else:
        message = None if command_succeeded else f"exit code {outcome.exit_code}"
    return TaskResult(
        name=task.name,
        template=template.name,
        phase=phase,
        inputs=task.inputs,
        output_parameters=output_parameters if phase is Phase.SUCCEEDED else {},
        output_artifacts=artifacts,
        result=_result(outcome.stdout) if phase is Phase.SUCCEEDED else None,
        stdout=outcome.stdout,
        stderr=outcome.stderr,
        exit_code=outcome.exit_code,
        message=message,
        duration_seconds=time.monotonic() - task.started,
    )


def _retry_backoff_delay(backoff: RetryBackoff, attempts: int) -> float:
    delay = backoff.duration_seconds
    for _ in range(attempts - 1):
        delay *= backoff.factor
        if backoff.cap_seconds is not None and delay >= backoff.cap_seconds:
            return backoff.cap_seconds
    if backoff.cap_seconds is not None:
        return min(delay, backoff.cap_seconds)
    return delay


def _result(stdout: str) -> str:
    # Matches Argo's WorkflowExecutor.CaptureScriptResult: remove exactly one trailing "\n",
    # then keep only the last 256 kB. Argo slices bytes, so a cut can split a UTF-8 character.
    result = stdout.removesuffix("\n")
    encoded = result.encode()
    if len(encoded) <= _MAX_RESULT_BYTES:
        return result
    logger.warning("task output is larger than 256 kB; only the last 256 kB were kept, as in Argo")
    return encoded[-_MAX_RESULT_BYTES:].decode(errors="replace")
