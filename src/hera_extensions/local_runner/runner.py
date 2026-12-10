"""Run a supported Hera workflow on the local machine."""

from __future__ import annotations

import platform
import sys
import threading
import time
from collections.abc import Mapping
from concurrent.futures import FIRST_COMPLETED
from concurrent.futures import Future
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import wait
from dataclasses import replace
from pathlib import Path
from typing import Any
from typing import Literal

from hera_extensions.local_runner import _attempts
from hera_extensions.local_runner import _fanout
from hera_extensions.local_runner import constructors
from hera_extensions.local_runner import templating
from hera_extensions.local_runner._definitions import DefinitionError
from hera_extensions.local_runner._definitions import workflow_manifest
from hera_extensions.local_runner._workspace import RunWorkspace
from hera_extensions.local_runner._workspace import open_workspace
from hera_extensions.local_runner.artifacts import ArtifactLimits
from hera_extensions.local_runner.exceptions import UnsupportedWorkflowError
from hera_extensions.local_runner.exceptions import WorkflowArgumentError
from hera_extensions.local_runner.executors import Executor
from hera_extensions.local_runner.executors import InProcessExecutor
from hera_extensions.local_runner.executors import SubprocessExecutor
from hera_extensions.local_runner.executors._docker import DockerRuntime
from hera_extensions.local_runner.results import Phase
from hera_extensions.local_runner.results import TaskResult
from hera_extensions.local_runner.results import WorkflowResult
from hera_extensions.local_runner.spec import ArtifactSpec
from hera_extensions.local_runner.spec import ContainerTemplate
from hera_extensions.local_runner.spec import GraphTemplate
from hera_extensions.local_runner.spec import Node
from hera_extensions.local_runner.spec import Plan
from hera_extensions.local_runner.spec import build_plan
from hera_extensions.logging import logger
from hera_extensions.validation import Issue
from hera_extensions.validation import ValidationSettings
from hera_extensions.validation import validate as validate_static

DEFAULT_MAX_PARALLEL = 4
CANCELLATION_POLL_INTERVAL = 0.05


def validate(
    workflow: Any,
    *,
    workflow_template: Any = None,
    validation: ValidationSettings | None = None,
    container_runtime: Literal["docker"] | None = None,
) -> list[Issue]:
    """Return issues from local capability, static Argo, and Kubernetes validation.

    Args:
        workflow: A Hera Workflow, WorkflowTemplate, ClusterWorkflowTemplate, CronWorkflow,
            or CronWorkflowTemplate, or the corresponding Argo manifest mapping.
        workflow_template: The local WorkflowTemplate or ClusterWorkflowTemplate (object or mapping)
            referenced by a CronWorkflow. No cluster lookup is performed.
        validation: Static Argo and Kubernetes validation groups to run. All groups are enabled by default.
        container_runtime: Set to `"docker"` to check the Container subset without contacting Docker.

    Returns:
        Findings identify their source, check group, field path, and message.
        An empty list means selected checks passed and the runner supports the workflow.
    """
    _, issues = _plan_workflow(workflow, workflow_template, validation, container_runtime)
    return issues


def run(
    workflow: Any,
    arguments: Mapping[str, Any] | None = None,
    *,
    workflow_template: Any = None,
    executor: Literal["subprocess", "in-process"] | Executor = "subprocess",
    container_runtime: Literal["docker"] | None = None,
    max_parallel: int = DEFAULT_MAX_PARALLEL,
    workdir: str | Path | None = None,
    artifact_limits: ArtifactLimits | None = None,
    validation: ValidationSettings | None = None,
    cancel_event: threading.Event | None = None,
) -> WorkflowResult:
    """Check `workflow`, run it locally, and return its result.

    No Argo server or Kubernetes API is contacted.
    A CronWorkflow runs once immediately without evaluating its schedule or scheduling conditions.
    A failed task does not raise an exception; check the result's `phase`.

    Args:
        workflow: A Hera Workflow, WorkflowTemplate, ClusterWorkflowTemplate, CronWorkflow,
            or CronWorkflowTemplate, or the corresponding Argo manifest mapping.
        arguments: Workflow parameter values that override the workflow's own `arguments`.
            Values that are not strings are JSON-encoded, as Hera does.
        workflow_template: The local WorkflowTemplate or ClusterWorkflowTemplate (object or mapping)
            referenced by a CronWorkflow. No cluster lookup is performed.
        executor: `"subprocess"` (default) runs each task in its own host Python process.
            `"in-process"` runs tasks one at a time in this interpreter for debugging.
            An object that implements `Executor` runs tasks your own way.
            For Workflow or Script template deadlines, it must implement
            `run_with_timeout(source, task_dir, timeout_seconds)` and accept fractional seconds.
        container_runtime: Set to `"docker"` to run Container templates with a local Docker Linux daemon.
        max_parallel: The most tasks that run at the same time. Ready tasks start in name order.
        workdir: A directory to keep task files in. Each run gets a new subdirectory.
            When omitted, a temporary directory is used and deleted after the run.
        artifact_limits: Required when reachable scripts declare input or output artifacts.
        validation: Static Argo and Kubernetes validation groups to run. All groups are enabled by default.
        cancel_event: When set by another thread, stop scheduling tasks, call `Executor.cancel()`, and raise
            `concurrent.futures.CancelledError`.

    Returns:
        The phase of the workflow and the result of every task.

    Raises:
        UnsupportedWorkflowError: The workflow uses unsupported features or is invalid. No task has run.
        WorkflowArgumentError: The workflow parameters are unknown or missing. No task has run.
        LocalRunnerError: Docker is selected for a reachable Container but is unavailable.
        CancelledError: `cancel_event` was set before the run completed.
        ValueError: Invalid parallelism, unknown executor or container runtime, or missing artifact limits.
        TypeError: An input is neither a supported Hera object nor a manifest mapping.
    """
    if max_parallel < 1:
        raise ValueError("max_parallel must be at least 1")
    plan, issues = _plan_workflow(workflow, workflow_template, validation, container_runtime)
    if issues or plan is None:
        raise UnsupportedWorkflowError(issues)
    if artifact_limits is None and any(
        template.input_artifacts or template.output_artifacts for template in plan.executables.values()
    ):
        raise ValueError("artifact_limits is required to run workflows with local artifacts")
    parameters = _workflow_parameters(plan, arguments or {})
    entry_inputs = _entry_inputs(plan.root, parameters, plan.entrypoint)
    on_exit_inputs = _entry_inputs(plan.on_exit, parameters, plan.on_exit.name) if plan.on_exit is not None else {}
    task_executor = _make_executor(executor)
    limit = min(max_parallel, task_executor.max_parallel or max_parallel)
    docker = None
    if any(isinstance(template, ContainerTemplate) for template in plan.executables.values()):
        _attempts.raise_if_cancelled(cancel_event)
        docker = DockerRuntime()

    with open_workspace(workdir, plan.entrypoint, artifact_limits) as workspace:
        return _Run(
            plan,
            parameters,
            entry_inputs,
            on_exit_inputs,
            task_executor,
            limit,
            workspace,
            docker=docker,
            cancel_event=cancel_event,
        ).execute()


def _plan_workflow(
    workflow: Any,
    workflow_template: Any,
    validation: ValidationSettings | None,
    container_runtime: Literal["docker"] | None,
) -> tuple[Plan | None, list[Issue]]:
    try:
        manifest = workflow_manifest(workflow, workflow_template)
    except DefinitionError as error:
        return None, [error.issue]
    plan, local_issues = build_plan(manifest, allow_containers=_allow_containers(container_runtime))
    if _has_lifecycle_hooks(manifest):
        logger.warning("workflow lifecycle hooks are ignored by the local runner")
    return plan, _combine_issues(local_issues, validate_static(manifest, validation))


def _combine_issues(local_issues: list[Issue], validation_issues: list[Issue]) -> list[Issue]:
    issues = list(local_issues)
    seen = {(issue.source, issue.check, issue.location, issue.message) for issue in local_issues}
    for issue in validation_issues:
        key = (issue.source, issue.check, issue.location, issue.message)
        if key not in seen:
            issues.append(issue)
            seen.add(key)
    return issues


def _has_lifecycle_hooks(value: Any) -> bool:
    if isinstance(value, Mapping):
        return "hooks" in value or any(_has_lifecycle_hooks(child) for child in value.values())
    if isinstance(value, list):
        return any(_has_lifecycle_hooks(child) for child in value)
    return False


def _allow_containers(runtime: Literal["docker"] | None) -> bool:
    if runtime not in (None, "docker"):
        raise ValueError(f"unknown container runtime {runtime!r}")
    return runtime == "docker"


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
        self.pending_since: dict[str, float | None] = {name: None for name in graph.nodes}
        self.prepared: dict[str, _attempts.TaskInvocation] = {}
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
        return (phase is Phase.FAILED and node.continue_on_failed) or (phase is Phase.ERROR and node.continue_on_error)

    def mark_pending_start(self, name: str) -> None:
        if self.pending_since[name] is None:
            self.pending_since[name] = time.monotonic()

    def take_pending(self, name: str) -> Node:
        self.pending_since.pop(name, None)
        self.prepared.pop(name, None)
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
                artifact_arguments=node.artifact_arguments,
                dependencies=node.dependencies,
                depends=node.depends,
                when=node.when,
                item=item,
            )
            self.pending_since[item_name] = None
        self._complete_dynamic_fanouts()

    def _complete_dynamic_fanouts(self) -> None:
        for name, (node, item_names) in self.dynamic_fanouts.items():
            if name in self.results or not all(item_name in self.results for item_name in item_names):
                continue
            phase = self._fanout_phase(item_names)
            failed_names = [item_name for item_name in item_names if self._failed(item_name)]
            self.results[name] = TaskResult(
                name=self.qualified(name),
                template=node.template,
                phase=phase,
                message=f"fan-out items did not succeed: {', '.join(failed_names)}" if failed_names else None,
            )
            logger.info("task %r %s", self.qualified(name), phase.value.lower())

    def _fanout_phase(self, item_names: tuple[str, ...]) -> Phase:
        phase = Phase.SUCCEEDED
        for name in item_names:
            item_phase = self.results[name].phase
            if item_phase is Phase.ERROR:
                return Phase.ERROR
            if item_phase is Phase.FAILED:
                phase = Phase.FAILED
        return phase

    def _failed(self, name: str) -> bool:
        result = self.results.get(name)
        return result is not None and result.phase in (Phase.FAILED, Phase.ERROR)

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
                dynamic = self.dynamic_fanouts.get(token.task)
                static_items = self.graph.static_fanouts.get(token.task)
                members = dynamic[1] if dynamic is not None else static_items
                if members is not None and token.phase == "AnySucceeded":
                    matches = any(self.results[name].phase is Phase.SUCCEEDED for name in members)
                elif members is not None and token.phase == "AllFailed":
                    matches = bool(members) and all(self.results[name].phase is Phase.FAILED for name in members)
                else:
                    actual_phase = (
                        self._fanout_phase(static_items) if static_items is not None else self.results[token.task].phase
                    )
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
        if not has_recovery_operator:
            return False
        for name in node.dependencies:
            if self._failed(name):
                return True
            group = self.dynamic_fanouts.get(name)
            if group is not None and any(self._failed(item) for item in group[1]):
                return True
        return False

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
            elif name in self.dynamic_fanouts:
                # An expanded prerequisite is not terminal until its items finish.
                pending.extend(self.dynamic_fanouts[name][1])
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
                    self.prepared.pop(name, None)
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
        self.prepared.clear()
        self._complete_dynamic_fanouts()

    def reference(self, reference: str, parameters: Mapping[str, str]) -> str:
        if reference == "workflow.status" and self.workflow_status is not None:
            return self.workflow_status
        match templating.classify(reference):
            case ("input", name):
                value = self.inputs.get(name)
            case ("workflow", name):
                value = parameters.get(name)
            case (prefix, name, field) if prefix == self.graph.reference_prefix:
                result = self.results.get(name)
                value = None
                if result is not None:
                    value = result.phase.value if field == "status" else result.result
            case (prefix, name, "parameter", parameter) if prefix == self.graph.reference_prefix:
                result = self.results.get(name)
                value = result.output_parameters.get(parameter) if result is not None else None
            case _:
                value = None
        if value is None:
            raise KeyError(reference)
        return value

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
        workspace: RunWorkspace,
        *,
        docker: DockerRuntime | None = None,
        cancel_event: threading.Event | None = None,
    ) -> None:
        self.plan = plan
        self.parameters = parameters
        self.entry_inputs = entry_inputs
        self.on_exit_inputs = on_exit_inputs
        self.executor = executor
        self.docker = docker
        self.max_parallel = max_parallel
        self.workspace = workspace
        self.cancel_event = cancel_event
        self._stop_event = threading.Event()
        self.workflow_deadline: float | None = None

    def _raise_if_cancelled(self) -> None:
        if self.cancel_event is not None and self.cancel_event.is_set():
            self._stop_event.set()
        _attempts.raise_if_cancelled(self._stop_event)

    def execute(self) -> WorkflowResult:
        if self.plan.active_deadline_seconds is not None:
            self.workflow_deadline = time.monotonic() + self.plan.active_deadline_seconds
        logger.info("running workflow entrypoint %r locally in %s", self.plan.entrypoint, self.workspace.root)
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
            run_dir=self.workspace.retained_root,
        )

    def _workflow_deadline_expired(self) -> bool:
        return self.workflow_deadline is not None and time.monotonic() >= self.workflow_deadline

    def _pending_timeout(self, node: Node) -> float | None:
        template = self.plan.executables.get(node.template)
        return None if template is None else template.pending_timeout_seconds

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
            timed_pending = []
            for name, node in scope.pending.items():
                timeout = self._pending_timeout(node)
                since = scope.pending_since.get(name)
                if timeout is not None and since is not None:
                    timed_pending.append((name, node, timeout, since))
            if not timed_pending:
                continue

            candidates = scope.pending_timeout_candidates()
            for name, node, timeout, since in sorted(timed_pending):
                if name not in candidates or since + timeout > now:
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
                candidates = scope.pending_timeout_candidates()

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
            self._stop_event.set()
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
                self._raise_if_cancelled()
                if self.plan.is_graph(node):
                    scope.take_pending(node.name)
                    scope.running.add(node.name)
                    self._open_child(scope, node)
                    changed = True
                elif node.is_dynamic_fanout:
                    scope.take_pending(node.name)
                    self._expand_dynamic_fanout(scope, node)
                    changed = True
                    # Its new items belong in the ready order before later nodes take slots.
                    break
                else:
                    task = scope.prepared.get(node.name)
                    if task is None:
                        task = self._prepare_task(scope, node)
                        if isinstance(task, TaskResult):
                            scope.take_pending(node.name)
                            scope.record(node.name, task)
                            changed = True
                            if scope.stop_scheduling:
                                break
                            continue
                        scope.prepared[node.name] = task

                    if len(running) < self.max_parallel:
                        scope.take_pending(node.name)
                        task = replace(task, started=time.monotonic())
                        scope.running.add(node.name)
                        future = pool.submit(
                            _attempts.run_attempts,
                            task,
                            self.executor,
                            self.cancel_event,
                            self._stop_event,
                            docker=self.docker,
                        )
                        running[future] = (scope, node.name)
                    else:
                        scope.mark_pending_start(node.name)
            if changed:
                continue

            parents_to_recheck: set[_Scope] = set()
            for scope in reversed(scopes):
                if scope in parents_to_recheck or not scope.done:
                    continue
                parent = self._parent(root, scope)
                if parent is not None:
                    scope.finish()
                    parent.record(scope.path[-1], self._scope_result(scope))
                    # Completing a child can make a parent's recovery branch ready.
                    parents_to_recheck.add(parent)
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

    def _expand_dynamic_fanout(self, scope: _Scope, node: Node) -> None:
        def fail(message: str) -> None:
            scope.record(
                node.name,
                TaskResult(name=scope.qualified(node.name), template=node.template, phase=Phase.ERROR, message=message),
            )

        if node.with_sequence_spec is not None:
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
                items = _fanout.sequence_items(sequence, dynamic=True)
            except _fanout.FanoutError as error:
                return fail(str(error))
            scope.expand_dynamic_fanout(node, items)
            return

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
            items = _fanout.dynamic_param_items(result)
        except _fanout.FanoutError as error:
            return fail(str(error))
        scope.expand_dynamic_fanout(node, items)

    def _open_child(self, scope: _Scope, node: Node) -> None:
        graph = self.plan.graphs[node.template]
        path = (*scope.path, node.name)

        def lookup(reference: str) -> str:
            return scope.reference(reference, self.parameters)

        try:
            arguments = {name: templating.substitute(value, lookup) for name, value in node.arguments.items()}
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
        message = f"child tasks did not succeed: {', '.join(sorted(not_succeeded))}" if failures else None
        output_parameters: dict[str, str] = {}
        if phase is Phase.SUCCEEDED:
            for output, (source, parameter) in scope.graph.output_parameters.items():
                result = scope.results[source]
                value = result.output_parameters.get(parameter)
                if value is None:
                    phase = Phase.ERROR
                    message = (
                        f"output parameter {output!r} is unavailable: "
                        f"{source!r} did not publish {parameter!r} ({result.phase.value})"
                    )
                    output_parameters.clear()
                    break
                output_parameters[output] = value
        return TaskResult(
            name=".".join(scope.path),
            template=scope.graph.name,
            phase=phase,
            inputs=dict(scope.inputs),
            output_parameters=output_parameters,
            message=message,
            duration_seconds=time.monotonic() - scope.started,
        )

    def _prepare_task(self, scope: _Scope, node: Node) -> _attempts.TaskInvocation | TaskResult:
        template = self.plan.executables[node.template]
        task_name = scope.qualified(node.name)
        started = time.monotonic()

        def lookup(reference: str) -> str:
            if node.item is not None:
                if reference == "item":
                    return templating.parameter_value(node.item)
                if reference.startswith("item.") and isinstance(node.item, dict):
                    value = node.item.get(reference.removeprefix("item."))
                    if value is not None:
                        return templating.parameter_value(value)
            return scope.reference(reference, self.parameters)

        try:
            if node.when is not None:
                result = lookup(node.when.reference)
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
            artifact_inputs: list[tuple[ArtifactSpec, Path, str]] = []
            for artifact in template.input_artifacts:
                binding = node.artifact_arguments[artifact.name]
                producer = scope.results[binding.task]
                if producer.phase is not Phase.SUCCEEDED:
                    message = (
                        f"input artifact {artifact.name!r} is unavailable: "
                        f"task {producer.name!r} {producer.phase.value}"
                    )
                    return TaskResult(name=task_name, template=node.template, phase=Phase.ERROR, message=message)
                producer_dir = self.workspace.root.joinpath(*scope.path, binding.task)
                artifact_inputs.append((artifact, producer_dir, binding.artifact))
            arguments = {name: templating.substitute(value, lookup) for name, value in node.arguments.items()}
            inputs = {p.name: arguments[p.name] if p.name in arguments else str(p.default) for p in template.inputs}
            program: str | tuple[str, ...]
            if not isinstance(template, ContainerTemplate) and template.entrypoint is not None:
                program = constructors.runner_source(
                    template.entrypoint, inputs, annotated_outputs=bool(template.output_parameters)
                )
            else:
                values = {f"inputs.parameters.{name}": value for name, value in inputs.items()}
                values.update({f"workflow.parameters.{k}": v for k, v in self.parameters.items()})
                if isinstance(template, ContainerTemplate):
                    program = (
                        *template.command,
                        *(templating.substitute(arg, values.__getitem__) for arg in template.args),
                    )
                else:
                    if scope.workflow_status is not None:
                        values["workflow.status"] = scope.workflow_status
                    program = templating.substitute(template.source, values.__getitem__)
            return _attempts.TaskInvocation(
                name=task_name,
                template=template,
                program=program,
                inputs=inputs,
                task_dir=self.workspace.root.joinpath(*scope.path, node.name),
                workspace=self.workspace,
                artifact_inputs=tuple(artifact_inputs),
                started=started,
                workflow_deadline=self.workflow_deadline if scope.workflow_status == "Running" else None,
                workflow_active_deadline_seconds=self.plan.active_deadline_seconds,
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

    def _warnings(self) -> tuple[str, ...]:
        host = f"host Python {platform.python_version()} ({sys.executable})"
        warnings = []
        for name, template in sorted(self.plan.executables.items()):
            if isinstance(template, ContainerTemplate):
                warnings.append(f"template {name!r} uses Docker image {template.image!r} with task networking disabled")
                continue
            image = template.image
            declared = f"declares image {image!r}" if image else "declares no image"
            warnings.append(f"template {name!r} {declared}; ran with {host} and the host environment")
        return tuple(warnings)
