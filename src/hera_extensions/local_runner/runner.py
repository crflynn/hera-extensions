"""Run a supported Hera workflow on the local machine."""

from __future__ import annotations

import json
import platform
import sys
import tempfile
import threading
import time
from collections.abc import Mapping
from concurrent.futures import FIRST_COMPLETED
from concurrent.futures import CancelledError
from concurrent.futures import Future
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import wait
from pathlib import Path
from typing import Any
from typing import Literal

from hera_extensions.local_runner import constructors
from hera_extensions.local_runner import templating
from hera_extensions.local_runner.exceptions import UnsupportedWorkflowError
from hera_extensions.local_runner.exceptions import WorkflowArgumentError
from hera_extensions.local_runner.executors import Executor
from hera_extensions.local_runner.executors import InProcessExecutor
from hera_extensions.local_runner.executors import SubprocessExecutor
from hera_extensions.local_runner.results import Phase
from hera_extensions.local_runner.results import TaskResult
from hera_extensions.local_runner.results import WorkflowResult
from hera_extensions.local_runner.spec import GraphTemplate
from hera_extensions.local_runner.spec import Node
from hera_extensions.local_runner.spec import Plan
from hera_extensions.local_runner.spec import RetryBackoff
from hera_extensions.local_runner.spec import _is_supported_item_list
from hera_extensions.local_runner.spec import _sequence_items
from hera_extensions.local_runner.spec import _SequenceError
from hera_extensions.local_runner.spec import build_plan
from hera_extensions.local_runner.spec import load_spec
from hera_extensions.logging import logger
from hera_extensions.validation import Issue
from hera_extensions.validation import ValidationSettings
from hera_extensions.validation import validate as validate_static

DEFAULT_MAX_PARALLEL = 4
MAX_RESULT_BYTES = 256 * 1024
"""Argo keeps at most the last 256 kB of a script's stdout as `outputs.result`."""
MAX_DYNAMIC_FANOUT_ITEMS = 10_000
CANCELLATION_POLL_INTERVAL = 0.05


def _retry_backoff_delay(backoff: RetryBackoff, attempts: int) -> float:
    delay = backoff.duration_seconds
    for _ in range(attempts - 1):
        delay *= backoff.factor
        if backoff.cap_seconds is not None and delay >= backoff.cap_seconds:
            return backoff.cap_seconds
    if backoff.cap_seconds is not None:
        return min(delay, backoff.cap_seconds)
    return delay


def validate(workflow: Any, *, validation: ValidationSettings | None = None) -> list[Issue]:
    """Return issues from local capability, static Argo, and Kubernetes validation.

    Args:
        workflow: A Hera `Workflow`, or an Argo Workflow manifest as a mapping.
        validation: Static Argo and Kubernetes validation groups to run. All groups are enabled by default.

    Returns:
        Findings identify their source, check group, field path, and message.
        An empty list means selected checks passed and the runner supports the workflow.
    """
    manifest = load_spec(workflow)
    _, local_issues = build_plan(manifest)
    validation_issues = validate_static(manifest, validation)
    return _combine_issues(local_issues, validation_issues)


def run(
    workflow: Any,
    arguments: Mapping[str, Any] | None = None,
    *,
    executor: Literal["subprocess", "in-process"] | Executor = "subprocess",
    max_parallel: int = DEFAULT_MAX_PARALLEL,
    workdir: str | Path | None = None,
    validation: ValidationSettings | None = None,
    cancel_event: threading.Event | None = None,
) -> WorkflowResult:
    """Check `workflow`, run it locally, and return its result.

    No Argo server or Kubernetes API is contacted.
    A failed task does not raise an exception; check the result's `phase`.

    Args:
        workflow: A Hera `Workflow`, or an Argo Workflow manifest as a mapping.
        arguments: Workflow parameter values that override the workflow's own `arguments`.
            Values that are not strings are JSON-encoded, as Hera does.
        executor: `"subprocess"` (default) runs each task in its own host Python process.
            `"in-process"` runs tasks one at a time in this interpreter for debugging.
            An object that implements `Executor` runs tasks your own way.
            For Workflow or Script template deadlines, it must implement
            `run_with_timeout(source, task_dir, timeout_seconds)`.
        max_parallel: The most tasks that run at the same time. Ready tasks start in name order.
        workdir: A directory to keep task files in. Each run gets a new subdirectory.
            When omitted, a temporary directory is used and deleted after the run.
        validation: Static Argo and Kubernetes validation groups to run. All groups are enabled by default.
        cancel_event: When set by another thread, stop scheduling tasks, call `Executor.cancel()`, and raise
            `concurrent.futures.CancelledError`.

    Returns:
        The phase of the workflow and the result of every task.

    Raises:
        UnsupportedWorkflowError: The workflow uses unsupported features or is invalid. No task has run.
        WorkflowArgumentError: The workflow parameters are unknown or missing. No task has run.
        CancelledError: `cancel_event` was set before the run completed.
        ValueError: `max_parallel` is less than 1, or the executor name is unknown.
        TypeError: `workflow` is neither a Hera `Workflow` nor a mapping.
    """
    if max_parallel < 1:
        raise ValueError("max_parallel must be at least 1")
    manifest = load_spec(workflow)
    plan, local_issues = build_plan(manifest)
    validation_issues = validate_static(manifest, validation)
    issues = _combine_issues(local_issues, validation_issues)
    if issues or plan is None:
        raise UnsupportedWorkflowError(issues)
    parameters = _workflow_parameters(plan, arguments or {})
    entry_inputs = _entry_inputs(plan.root, parameters, plan.entrypoint)
    on_exit_inputs = _entry_inputs(plan.on_exit, parameters, plan.on_exit.name) if plan.on_exit is not None else {}
    task_executor = _make_executor(executor)
    limit = min(max_parallel, task_executor.max_parallel or max_parallel)

    if workdir is None:
        with tempfile.TemporaryDirectory(prefix="hera-local-") as temporary:
            return _Run(
                plan,
                parameters,
                entry_inputs,
                on_exit_inputs,
                task_executor,
                limit,
                Path(temporary),
                keep=False,
                cancel_event=cancel_event,
            ).execute()
    root = Path(workdir)
    root.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix=f"{plan.entrypoint}-", dir=root))
    return _Run(
        plan,
        parameters,
        entry_inputs,
        on_exit_inputs,
        task_executor,
        limit,
        run_dir,
        keep=True,
        cancel_event=cancel_event,
    ).execute()


def _combine_issues(local_issues: list[Issue], validation_issues: list[Issue]) -> list[Issue]:
    issues = list(local_issues)
    seen = {(issue.source, issue.check, issue.location, issue.message) for issue in local_issues}
    for issue in validation_issues:
        key = (issue.source, issue.check, issue.location, issue.message)
        if key not in seen:
            issues.append(issue)
            seen.add(key)
    return issues


def _make_executor(executor: Literal["subprocess", "in-process"] | Executor) -> Executor:
    if executor == "subprocess":
        return SubprocessExecutor()
    if executor == "in-process":
        return InProcessExecutor()
    if isinstance(executor, str):
        raise ValueError(f"unknown executor {executor!r}")
    return executor


def _workflow_parameters(plan: Plan, overrides: Mapping[str, Any]) -> dict[str, str]:
    unknown = sorted(set(overrides) - set(plan.workflow_parameters))
    if unknown:
        raise WorkflowArgumentError(f"unknown workflow parameter(s): {', '.join(unknown)}")
    values: dict[str, str] = {}
    missing: list[str] = []
    for name, default in plan.workflow_parameters.items():
        if name in overrides:
            value = overrides[name]
            values[name] = templating.parameter_value(value)
        elif default is not None:
            values[name] = default
        else:
            missing.append(name)
    if missing:
        raise WorkflowArgumentError(f"missing value for workflow parameter(s): {', '.join(missing)}")
    return values


def _entry_inputs(graph: GraphTemplate, parameters: Mapping[str, str], name: str) -> dict[str, str]:
    """Bind graph inputs from workflow parameters of the same name, then from defaults."""
    values: dict[str, str] = {}
    missing: list[str] = []
    for parameter in graph.inputs:
        if parameter.name in parameters:
            values[parameter.name] = parameters[parameter.name]
        elif parameter.default is not None:
            values[parameter.name] = parameter.default
        else:
            missing.append(parameter.name)
    if missing:
        raise WorkflowArgumentError(
            f"template {name!r} input(s) {', '.join(missing)} need a workflow parameter or a default"
        )
    return values


class _Scope:
    """One running DAG or Steps template: the entrypoint, or a task or step that calls such a template.

    Each scope has its own nodes, results, and fail-fast state, as each Argo DAG or Steps node does.
    """

    def __init__(
        self, graph: GraphTemplate, path: tuple[str, ...], inputs: dict[str, str], workflow_status: str | None = None
    ) -> None:
        self.graph = graph
        self.path = path
        self.inputs = inputs
        self.workflow_status = workflow_status
        self.started = time.monotonic()
        self.pending: dict[str, Node] = dict(graph.nodes)
        self.pending_since: dict[str, float | None] = {
            name: self.started if graph.kind != "steps" or not node.dependencies else None
            for name, node in graph.nodes.items()
        }
        self.running: set[str] = set()
        self.results: dict[str, TaskResult] = {}
        self.children: dict[str, _Scope] = {}
        self.dynamic_fanouts: dict[str, tuple[Node, tuple[str, ...]]] = {}
        self.stop_scheduling = False

    def qualified(self, name: str) -> str:
        return ".".join([*self.path, name])

    @property
    def done(self) -> bool:
        return not self.running and (self.stop_scheduling or not self.pending)

    def record(self, name: str, result: TaskResult) -> None:
        self.running.discard(name)
        self.results[name] = result
        logger.info("task %r %s", result.name, result.phase.value.lower())
        if (
            result.phase in (Phase.FAILED, Phase.ERROR)
            and self.graph.fail_fast
            and not self._continues(name, result.phase)
        ):
            self.stop_scheduling = True
        self._complete_dynamic_fanouts()

    def _continues(self, name: str, phase: Phase) -> bool:
        node = self.graph.nodes.get(name)
        if node is None:
            node = self.graph.nodes.get(name.partition("[")[0])
        if node is None:
            return False
        return (phase is Phase.FAILED and node.continue_on_failed) or (
            phase is Phase.ERROR and node.continue_on_error
        )

    def mark_pending_start(self, name: str) -> None:
        if self.pending_since[name] is None:
            self.pending_since[name] = time.monotonic()

    def take_pending(self, name: str) -> Node:
        self.pending_since.pop(name, None)
        return self.pending.pop(name)

    def pending_timeout_candidates(self) -> set[str]:
        if not self.stop_scheduling:
            return set(self.pending)
        candidates = self._recoverable_dependencies()
        candidates.update(node.name for node in self.ready())
        return candidates.intersection(self.pending)

    def expand_dynamic_fanout(self, node: Node, items: list[Any]) -> None:
        item_names = tuple(f"{node.name}[{index}]" for index in range(len(items)))
        self.dynamic_fanouts[node.name] = (node, item_names)
        for item_name, item in zip(item_names, items, strict=True):
            self.pending[item_name] = Node(
                name=item_name,
                template=node.template,
                arguments=node.arguments,
                dependencies=frozenset(),
                when=node.when,
                item=item,
            )
            self.pending_since[item_name] = time.monotonic()
        self._complete_dynamic_fanouts()

    def _complete_dynamic_fanouts(self) -> None:
        for name, (node, item_names) in self.dynamic_fanouts.items():
            if name in self.results or not all(item_name in self.results for item_name in item_names):
                continue
            item_results = [self.results[item_name] for item_name in item_names]
            if any(result.phase is Phase.ERROR for result in item_results):
                phase = Phase.ERROR
            elif any(result.phase is Phase.FAILED for result in item_results):
                phase = Phase.FAILED
            else:
                phase = Phase.SUCCEEDED
            failed_names = [
                item_name for item_name in item_names if self.results[item_name].phase in (Phase.FAILED, Phase.ERROR)
            ]
            self.results[name] = TaskResult(
                name=self.qualified(name),
                template=node.template,
                phase=phase,
                message=f"fan-out items did not succeed: {', '.join(failed_names)}" if failed_names else None,
            )
            logger.info("task %r %s", self.qualified(name), phase.value.lower())

    def _dependency_satisfied(self, node: Node) -> bool:
        if node.depends is None:
            if self.graph.kind == "steps":
                return all(
                    self.results[name].phase in (Phase.SUCCEEDED, Phase.SKIPPED)
                    or self._continues(name, self.results[name].phase)
                    for name in node.dependencies
                )
            return all(
                self.results[name].phase is Phase.SUCCEEDED or self._continues(name, self.results[name].phase)
                for name in node.dependencies
            )
        values: list[bool] = []
        for token in node.depends:
            if token.kind == "status":
                assert token.task is not None and token.phase is not None
                actual_phase = self.results[token.task].phase
                if token.task in self.dynamic_fanouts and token.phase in ("AnySucceeded", "AllFailed"):
                    item_names = self.dynamic_fanouts[token.task][1]
                    if token.phase == "AnySucceeded":
                        matches = any(self.results[item_name].phase is Phase.SUCCEEDED for item_name in item_names)
                    else:
                        matches = bool(item_names) and all(
                            self.results[item_name].phase is Phase.FAILED for item_name in item_names
                        )
                else:
                    matches = (
                        actual_phase is Phase.ERROR if token.phase == "Errored" else actual_phase.value == token.phase
                    )
                if not matches and token.phase == "Succeeded" and self._continues(token.task, actual_phase):
                    matches = True
                values.append(matches)
            elif token.kind == "not":
                values.append(not values.pop())
            else:
                right = values.pop()
                left = values.pop()
                values.append(left and right if token.kind == "and" else left or right)
        return values[-1] if values else True

    def _recovery_candidate(self, node: Node) -> bool:
        """Whether an explicit failure/error branch or OR expression can still match after failure or error."""
        if node.depends is None:
            return False
        has_recovery_operator = any(
            token.kind in ("or", "not")
            or (token.kind == "status" and token.phase in ("Failed", "Errored", "AnySucceeded", "AllFailed"))
            for token in node.depends
        )
        return has_recovery_operator and any(
            name in self.results and self.results[name].phase in (Phase.FAILED, Phase.ERROR)
            for name in node.dependencies
        )

    def _recoverable_dependencies(self) -> set[str]:
        """Return unstarted prerequisites needed to evaluate a matching recovery expression."""
        pending: list[str] = []
        for node in self.pending.values():
            if self._recovery_candidate(node):
                pending.extend(node.dependencies)
        needed: set[str] = set()
        while pending:
            name = pending.pop()
            if name in self.results or name in needed:
                continue
            needed.add(name)
            prerequisite = self.pending.get(name)
            if prerequisite is not None:
                pending.extend(prerequisite.dependencies)
        return needed

    def omit_blocked(self) -> None:
        """Omit pending nodes whose dependencies are terminal but whose condition is false."""
        changed = True
        while changed:
            changed = False
            for name in sorted(self.pending):
                node = self.pending[name]
                if all(
                    dependency in self.results for dependency in node.dependencies
                ) and not self._dependency_satisfied(node):
                    message = f"depends expression did not match: {', '.join(sorted(node.dependencies))}"
                    self.results[name] = TaskResult(
                        name=self.qualified(name), template=node.template, phase=Phase.OMITTED, message=message
                    )
                    self.pending_since.pop(name, None)
                    del self.pending[name]
                    changed = True

    def ready(self) -> list[Node]:
        ready = [
            node
            for node in self.pending.values()
            if all(dependency in self.results for dependency in node.dependencies) and self._dependency_satisfied(node)
        ]
        if not self.stop_scheduling:
            return ready
        recoverable = self._recoverable_dependencies()
        return [node for node in ready if self._recovery_candidate(node) or node.name in recoverable]

    def finish(self) -> None:
        """Mark the nodes that never started because the scope stopped scheduling."""
        for name in sorted(self.pending):
            reason = "not started because another task failed (fail-fast)"
            self.results[name] = TaskResult(
                name=self.qualified(name), template=self.pending[name].template, phase=Phase.OMITTED, message=reason
            )
        self.pending.clear()
        self.pending_since.clear()
        self._complete_dynamic_fanouts()

    def context(self, parameters: Mapping[str, str]) -> dict[str, str]:
        context = {f"inputs.parameters.{k}": v for k, v in self.inputs.items()}
        context.update({f"workflow.parameters.{k}": v for k, v in parameters.items()})
        if self.workflow_status is not None:
            context["workflow.status"] = self.workflow_status
        for name, result in self.results.items():
            context[f"{self.graph.reference_prefix}.{name}.status"] = result.phase.value
            if result.result is not None:
                context[f"{self.graph.reference_prefix}.{name}.outputs.result"] = result.result
        return context

    def ordered_results(self) -> dict[str, TaskResult]:
        """Return every result in this scope and its children, each parent before its children."""
        ordered: dict[str, TaskResult] = {}
        for name in self.graph.nodes:
            ordered[self.qualified(name)] = self.results[name]
            if name in self.children:
                ordered.update(self.children[name].ordered_results())
            if name in self.dynamic_fanouts:
                for item_name in self.dynamic_fanouts[name][1]:
                    ordered[self.qualified(item_name)] = self.results[item_name]
        return ordered


class _Run:
    def __init__(
        self,
        plan: Plan,
        parameters: dict[str, str],
        entry_inputs: dict[str, str],
        on_exit_inputs: dict[str, str],
        executor: Executor,
        max_parallel: int,
        run_dir: Path,
        *,
        keep: bool,
        cancel_event: threading.Event | None = None,
    ) -> None:
        self.plan = plan
        self.parameters = parameters
        self.entry_inputs = entry_inputs
        self.on_exit_inputs = on_exit_inputs
        self.executor = executor
        self.max_parallel = max_parallel
        self.run_dir = run_dir
        self.keep = keep
        self.cancel_event = cancel_event
        self.workflow_deadline: float | None = None

    def execute(self) -> WorkflowResult:
        if self.plan.active_deadline_seconds is not None:
            self.workflow_deadline = time.monotonic() + self.plan.active_deadline_seconds
        logger.info("running workflow entrypoint %r locally in %s", self.plan.entrypoint, self.run_dir)
        root = _Scope(self.plan.root, (), self.entry_inputs, workflow_status="Running")
        with ThreadPoolExecutor(max_workers=self.max_parallel, thread_name_prefix="hera-local") as pool:
            self._execute_scope(root, pool)
            tasks = root.ordered_results()
            entrypoint_result = self._scope_result(root)
            entrypoint_phase = entrypoint_result.phase
            if self._workflow_deadline_expired() and entrypoint_phase is Phase.SUCCEEDED:
                entrypoint_phase = Phase.FAILED
            workflow_status = entrypoint_phase.value
            on_exit_result = None
            if self.plan.on_exit is not None:
                on_exit = _Scope(self.plan.on_exit, ("onExit",), self.on_exit_inputs, workflow_status=workflow_status)
                self._execute_scope(on_exit, pool)
                on_exit_result = self._scope_result(on_exit)
                tasks.update(on_exit.ordered_results())

        phase = entrypoint_phase
        if on_exit_result is not None:
            if on_exit_result.phase is Phase.ERROR:
                phase = Phase.ERROR
            elif phase is Phase.SUCCEEDED and on_exit_result.phase is Phase.FAILED:
                phase = Phase.FAILED

        logger.info("workflow %s", phase.value.lower())
        return WorkflowResult(
            phase=phase,
            entrypoint=self.plan.entrypoint,
            parameters=dict(self.parameters),
            tasks=tasks,
            warnings=self._warnings(),
            run_dir=self.run_dir if self.keep else None,
        )

    def _workflow_deadline_expired(self) -> bool:
        return self.workflow_deadline is not None and time.monotonic() >= self.workflow_deadline

    def _pending_timeout(self, node: Node) -> float | None:
        script = self.plan.scripts.get(node.template)
        return None if script is None else script.pending_timeout_seconds

    def _next_pending_timeout(self, root: _Scope) -> float | None:
        now = time.monotonic()
        deadlines = []
        for scope in self._open_scopes(root):
            for name in scope.pending_timeout_candidates():
                timeout = self._pending_timeout(scope.pending[name])
                since = scope.pending_since.get(name)
                if timeout is not None and since is not None:
                    deadlines.append(since + timeout)
        return max(0.0, min(deadlines) - now) if deadlines else None

    def _expire_pending(self, root: _Scope) -> None:
        now = time.monotonic()
        for scope in self._open_scopes(root):
            for name in sorted(scope.pending):
                if name not in scope.pending_timeout_candidates():
                    continue
                node = scope.pending.get(name)
                if node is None:
                    continue
                timeout = self._pending_timeout(node)
                since = scope.pending_since.get(name)
                if timeout is None or since is None or since + timeout > now:
                    continue
                scope.take_pending(name)
                scope.record(
                    name,
                    TaskResult(
                        name=scope.qualified(name),
                        template=node.template,
                        phase=Phase.FAILED,
                        message=f"pending timeout {timeout:g}s exceeded",
                        duration_seconds=now - since,
                    ),
                )

    def _raise_if_cancelled(self) -> None:
        if self.cancel_event is not None and self.cancel_event.is_set():
            raise CancelledError("workflow run cancelled")

    def _execute_scope(self, scope: _Scope, pool: ThreadPoolExecutor) -> None:
        running: dict[Future[TaskResult], tuple[_Scope, str]] = {}
        try:
            while True:
                self._raise_if_cancelled()
                self._expire_pending(scope)
                self._start_ready(scope, pool, running)
                if scope.done:
                    break
                timeout = self._next_pending_timeout(scope)
                if not running:
                    if timeout is None:
                        raise RuntimeError("the scheduler has no running task and no task it can start")
                    if self.cancel_event is not None:
                        self.cancel_event.wait(min(timeout, CANCELLATION_POLL_INTERVAL))
                    elif timeout > 0:
                        time.sleep(timeout)
                    continue
                if self.cancel_event is not None:
                    timeout = (
                        CANCELLATION_POLL_INTERVAL if timeout is None else min(timeout, CANCELLATION_POLL_INTERVAL)
                    )
                done, _ = wait(running, timeout=timeout, return_when=FIRST_COMPLETED)
                if not done:
                    continue
                for future in done:
                    task_scope, name = running.pop(future)
                    task_scope.record(name, future.result())
        except BaseException:
            self.executor.cancel()
            raise
        scope.finish()

    def _start_ready(
        self, root: _Scope, pool: ThreadPoolExecutor, running: dict[Future[TaskResult], tuple[_Scope, str]]
    ) -> None:
        """Start ready nodes in name order across all scopes, and close scopes that have finished.

        Starting a nested template only opens a scope, and closing one records its result in the parent,
        which can make more nodes ready, so this repeats until nothing changes.
        """
        changed = True
        while changed:
            changed = False
            scopes = self._open_scopes(root)
            for scope in scopes:
                scope.omit_blocked()
            ready = sorted(
                ((scope.qualified(node.name), scope, node) for scope in scopes for node in scope.ready()),
                key=lambda item: item[0],
            )
            for _, scope, node in ready:
                scope.mark_pending_start(node.name)
            for _, scope, node in ready:
                self._raise_if_cancelled()
                if self.plan.is_graph(node):
                    scope.take_pending(node.name)
                    scope.running.add(node.name)
                    self._open_child(scope, node)
                    changed = True
                elif (
                    node.with_param_from is not None
                    or node.with_param_input is not None
                    or node.with_param_parameter is not None
                    or node.with_sequence_sources is not None
                    or node.with_sequence_parameters is not None
                    or node.with_sequence_inputs is not None
                    or node.with_sequence_format_parameter is not None
                    or node.with_sequence_format_source is not None
                    or node.with_sequence_format_input is not None
                ):
                    scope.take_pending(node.name)
                    if not self._expand_dynamic_fanout(scope, node):
                        changed = True
                        if scope.stop_scheduling:
                            break
                    else:
                        changed = True
                elif len(running) < self.max_parallel:
                    scope.take_pending(node.name)
                    scope.running.add(node.name)
                    running[pool.submit(self._run_node, scope, node)] = (scope, node.name)
            for scope in reversed(scopes):
                parent = self._parent(root, scope)
                if parent is not None and scope.done:
                    scope.finish()
                    parent.record(scope.path[-1], self._scope_result(scope))
                    changed = True

    def _open_scopes(self, root: _Scope) -> list[_Scope]:
        """Return the scopes that are still running, each parent before its children."""
        scopes: list[_Scope] = []

        def collect(scope: _Scope) -> None:
            scopes.append(scope)
            for name, child in scope.children.items():
                if name in scope.running:
                    collect(child)

        collect(root)
        return scopes

    def _parent(self, root: _Scope, scope: _Scope) -> _Scope | None:
        if scope is root:
            return None
        parent = None
        current = root
        for name in scope.path[len(root.path) :]:
            parent = current
            current = current.children[name]
        return parent

    def _expand_dynamic_fanout(self, scope: _Scope, node: Node) -> bool:
        def fail(message: str) -> bool:
            scope.record(
                node.name,
                TaskResult(name=scope.qualified(node.name), template=node.template, phase=Phase.ERROR, message=message),
            )
            return False

        if (
            node.with_sequence_sources is not None
            or node.with_sequence_parameters is not None
            or node.with_sequence_inputs is not None
            or node.with_sequence_format_parameter is not None
            or node.with_sequence_format_source is not None
            or node.with_sequence_format_input is not None
        ):
            assert node.with_sequence_spec is not None
            sequence = dict(node.with_sequence_spec)
            if node.with_sequence_sources is not None:
                for field, source_task in node.with_sequence_sources.items():
                    source = scope.results[source_task]
                    if source.result is None:
                        return fail(f"withSequence {field} source task {source_task!r} has no result")
                    sequence[field] = source.result
            if node.with_sequence_parameters is not None:
                for field, parameter in node.with_sequence_parameters.items():
                    value = self.parameters.get(parameter)
                    if value is None:
                        return fail(f"withSequence {field} workflow parameter {parameter!r} has no value")
                    sequence[field] = value
            if node.with_sequence_inputs is not None:
                for field, parameter in node.with_sequence_inputs.items():
                    value = scope.inputs.get(parameter)
                    if value is None:
                        return fail(f"withSequence {field} input parameter {parameter!r} has no value")
                    sequence[field] = value
            if node.with_sequence_format_parameter is not None:
                value = self.parameters.get(node.with_sequence_format_parameter)
                if value is None:
                    return fail(
                        f"withSequence format workflow parameter {node.with_sequence_format_parameter!r} has no value"
                    )
                sequence["format"] = value
            if node.with_sequence_format_source is not None:
                source = scope.results[node.with_sequence_format_source]
                if source.result is None:
                    return fail(f"withSequence format source task {node.with_sequence_format_source!r} has no result")
                sequence["format"] = source.result
            if node.with_sequence_format_input is not None:
                value = scope.inputs.get(node.with_sequence_format_input)
                if value is None:
                    return fail(f"withSequence format input parameter {node.with_sequence_format_input!r} has no value")
                sequence["format"] = value
            try:
                items = _sequence_items(sequence, dynamic=True)
            except _SequenceError as error:
                return fail(str(error))
            scope.expand_dynamic_fanout(node, items)
            return True

        if node.with_param_input is not None:
            result = scope.inputs.get(node.with_param_input)
            if result is None:
                return fail(f"withParam input parameter {node.with_param_input!r} has no value")
        elif node.with_param_parameter is not None:
            result = self.parameters.get(node.with_param_parameter)
            if result is None:
                return fail(f"withParam workflow parameter {node.with_param_parameter!r} has no value")
        else:
            assert node.with_param_from is not None
            source = scope.results[node.with_param_from]
            if source.result is None:
                return fail(f"withParam source {node.with_param_from!r} has no result")
            result = source.result
        try:
            items = json.loads(result)
        except (ValueError, RecursionError) as error:
            return fail(f"withParam result is not valid JSON: {error}")
        if not _is_supported_item_list(items):
            message = (
                "withParam result must be a JSON array of supported scalar values "
                "or objects with supported scalar fields"
            )
        elif len(items) > MAX_DYNAMIC_FANOUT_ITEMS:
            message = f"withParam result cannot contain more than {MAX_DYNAMIC_FANOUT_ITEMS:,} items"
        else:
            scope.expand_dynamic_fanout(node, items)
            return True
        return fail(message)

    def _open_child(self, scope: _Scope, node: Node) -> None:
        graph = self.plan.graphs[node.template]
        path = (*scope.path, node.name)
        try:
            context = scope.context(self.parameters)
            arguments = {name: templating.substitute(value, context) for name, value in node.arguments.items()}
        except Exception as error:  # an internal error, not a task failure
            logger.exception("task %r could not start", scope.qualified(node.name))
            scope.record(
                node.name,
                TaskResult(
                    name=scope.qualified(node.name),
                    template=node.template,
                    phase=Phase.ERROR,
                    message=f"{type(error).__name__}: {error}",
                ),
            )
            return
        inputs = {p.name: arguments[p.name] if p.name in arguments else str(p.default) for p in graph.inputs}
        logger.info("task %r started template %r", ".".join(path), graph.name)
        scope.children[node.name] = _Scope(graph, path, inputs, workflow_status=scope.workflow_status)

    def _scope_result(self, scope: _Scope) -> TaskResult:
        not_succeeded = [
            name
            for name, result in scope.results.items()
            if name not in scope.dynamic_fanouts and result.phase is not Phase.SUCCEEDED
        ]
        failures = [
            name
            for name, result in scope.results.items()
            if name not in scope.dynamic_fanouts and result.phase in (Phase.FAILED, Phase.ERROR)
        ]
        errors = [
            name
            for name, result in scope.results.items()
            if name not in scope.dynamic_fanouts and result.phase is Phase.ERROR
        ]
        phase = Phase.SUCCEEDED
        if failures:
            phase = Phase.ERROR if errors and scope.graph.kind != "steps" else Phase.FAILED
        return TaskResult(
            name=".".join(scope.path),
            template=scope.graph.name,
            phase=phase,
            inputs=dict(scope.inputs),
            message=f"child tasks did not succeed: {', '.join(sorted(not_succeeded))}" if failures else None,
            duration_seconds=time.monotonic() - scope.started,
        )

    def _run_node(self, scope: _Scope, node: Node) -> TaskResult:
        script = self.plan.scripts[node.template]
        task_name = scope.qualified(node.name)
        started = time.monotonic()
        try:
            context = scope.context(self.parameters)
            if node.item is not None:
                context["item"] = templating.parameter_value(node.item)
                if isinstance(node.item, dict):
                    for key, value in node.item.items():
                        context[f"item.{key}"] = templating.parameter_value(value)
            if node.when is not None:
                result = context[node.when.reference]
                matches = result == node.when.value
                if node.when.operator == "!=":
                    matches = not matches
                if not matches:
                    message = (
                        f"when condition did not match {node.when.value!r}"
                        if node.when.operator == "=="
                        else f"when condition matched {node.when.value!r}"
                    )
                    return TaskResult(
                        name=task_name,
                        template=node.template,
                        phase=Phase.SKIPPED,
                        message=message,
                        duration_seconds=0,
                    )
            arguments = {name: templating.substitute(value, context) for name, value in node.arguments.items()}
            inputs = {p.name: arguments[p.name] if p.name in arguments else str(p.default) for p in script.inputs}
            if script.entrypoint is not None:
                source = constructors.runner_source(script.entrypoint, inputs)
            else:
                source_values = {f"inputs.parameters.{name}": value for name, value in inputs.items()}
                source_values.update({f"workflow.parameters.{k}": v for k, v in self.parameters.items()})
                if "workflow.status" in context:
                    source_values["workflow.status"] = context["workflow.status"]
                source = templating.substitute(script.source, source_values)
            workflow_deadline_applies = self.workflow_deadline is not None and scope.workflow_status == "Running"
            run_with_timeout = getattr(self.executor, "run_with_timeout", None)
            if (
                script.active_deadline_seconds is not None
                or script.timeout_seconds is not None
                or workflow_deadline_applies
            ) and not callable(run_with_timeout):
                raise RuntimeError(
                    "executor does not support activeDeadlineSeconds or template timeout; use SubprocessExecutor"
                )
            retry_started = time.monotonic()
            outcome = None
            workflow_deadline_limited = False
            template_timeout_limited = False
            workflow_deadline_expired_before_attempt = False
            template_timeout_expired_before_attempt = False
            for attempt in range(script.retry_limit + 1):
                self._raise_if_cancelled()
                attempt_timeout_seconds = script.active_deadline_seconds
                attempt_workflow_deadline_limited = False
                attempt_template_timeout_limited = False
                if workflow_deadline_applies:
                    assert self.workflow_deadline is not None
                    remaining_seconds = int(self.workflow_deadline - time.monotonic())
                    if remaining_seconds <= 0:
                        workflow_deadline_expired_before_attempt = True
                        break
                    if attempt_timeout_seconds is None or remaining_seconds <= attempt_timeout_seconds:
                        attempt_timeout_seconds = remaining_seconds
                        attempt_workflow_deadline_limited = True
                # Argo's template timeout spans attempts and backoff; activeDeadlineSeconds is per attempt.
                if script.timeout_seconds is not None:
                    remaining_seconds = int(script.timeout_seconds - (time.monotonic() - started))
                    if remaining_seconds <= 1:
                        template_timeout_expired_before_attempt = True
                        break
                    if attempt_timeout_seconds is None or remaining_seconds < attempt_timeout_seconds:
                        attempt_timeout_seconds = remaining_seconds
                        attempt_template_timeout_limited = True
                workflow_deadline_limited = attempt_workflow_deadline_limited
                template_timeout_limited = attempt_template_timeout_limited
                retry_error = None
                try:
                    if attempt_timeout_seconds is None:
                        outcome = self.executor.run(source, self.run_dir.joinpath(*scope.path, node.name))
                    else:
                        outcome = run_with_timeout(
                            source,
                            self.run_dir.joinpath(*scope.path, node.name),
                            attempt_timeout_seconds,
                        )
                except Exception as error:
                    retry_error = error
                    if script.retry_policy not in {"Always", "OnError"} or attempt == script.retry_limit:
                        raise
                else:
                    if (
                        (outcome.exit_code == 0 and not outcome.timed_out)
                        or attempt == script.retry_limit
                        or script.retry_policy == "OnError"
                        or (outcome.timed_out and attempt_workflow_deadline_limited)
                        or (outcome.timed_out and attempt_template_timeout_limited)
                    ):
                        break
                backoff = script.retry_backoff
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
                if workflow_deadline_applies and self.workflow_deadline is not None:
                    delay = min(delay, max(0.0, self.workflow_deadline - time.monotonic()))
                if script.timeout_seconds is not None:
                    delay = min(delay, max(0.0, script.timeout_seconds - (time.monotonic() - started)))
                if delay > 0:
                    if self.cancel_event is None:
                        time.sleep(delay)
                    else:
                        self.cancel_event.wait(delay)
            if outcome is None:
                if workflow_deadline_expired_before_attempt:
                    message = (
                        f"workflow activeDeadlineSeconds {self.plan.active_deadline_seconds} "
                        "expired before task start"
                    )
                else:
                    message = f"template timeout {script.timeout_seconds:g}s expired before task start"
                return TaskResult(
                    name=task_name,
                    template=node.template,
                    phase=Phase.FAILED,
                    inputs=inputs,
                    message=message,
                    duration_seconds=time.monotonic() - started,
                )
        except Exception as error:  # an internal error, not a task failure
            self._raise_if_cancelled()
            logger.exception("task %r could not run", task_name)
            return TaskResult(
                name=task_name,
                template=node.template,
                phase=Phase.ERROR,
                message=f"{type(error).__name__}: {error}",
                duration_seconds=time.monotonic() - started,
            )
        succeeded = outcome.exit_code == 0 and not outcome.timed_out
        if workflow_deadline_expired_before_attempt:
            message = f"workflow activeDeadlineSeconds {self.plan.active_deadline_seconds} expired before retry"
        elif template_timeout_expired_before_attempt:
            message = f"template timeout {script.timeout_seconds:g}s expired before retry"
        elif outcome.timed_out and workflow_deadline_limited:
            message = f"workflow activeDeadlineSeconds {self.plan.active_deadline_seconds} exceeded"
        elif outcome.timed_out and template_timeout_limited:
            message = f"template timeout {script.timeout_seconds:g}s exceeded"
        elif outcome.timed_out:
            message = f"activeDeadlineSeconds {script.active_deadline_seconds} exceeded"
        else:
            message = None if succeeded else f"exit code {outcome.exit_code}"
        return TaskResult(
            name=task_name,
            template=node.template,
            phase=Phase.SUCCEEDED if succeeded else Phase.FAILED,
            inputs=inputs,
            result=_result(outcome.stdout) if succeeded else None,
            stdout=outcome.stdout,
            stderr=outcome.stderr,
            exit_code=outcome.exit_code,
            message=message,
            duration_seconds=time.monotonic() - started,
        )

    def _warnings(self) -> tuple[str, ...]:
        host = f"host Python {platform.python_version()} ({sys.executable})"
        warnings = []
        for name in sorted(self.plan.scripts):
            image = self.plan.scripts[name].image
            declared = f"declares image {image!r}" if image else "declares no image"
            warnings.append(f"template {name!r} {declared}; ran with {host} and the host environment")
        return tuple(warnings)


def _result(stdout: str) -> str:
    # Matches Argo's WorkflowExecutor.CaptureScriptResult: remove exactly one trailing "\n",
    # then keep only the last 256 kB. Argo slices bytes, so a cut can split a UTF-8 character.
    result = stdout.removesuffix("\n")
    encoded = result.encode()
    if len(encoded) <= MAX_RESULT_BYTES:
        return result
    logger.warning("task output is larger than 256 kB; only the last 256 kB were kept, as in Argo")
    return encoded[-MAX_RESULT_BYTES:].decode(errors="replace")
