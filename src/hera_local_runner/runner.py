"""Run a supported Hera workflow on the local machine."""

from __future__ import annotations

import platform
import sys
import tempfile
import time
from collections.abc import Mapping
from concurrent.futures import FIRST_COMPLETED
from concurrent.futures import Future
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import wait
from pathlib import Path
from typing import Any
from typing import Literal

from hera_local_runner import constructors
from hera_local_runner import templating
from hera_local_runner.exceptions import Issue
from hera_local_runner.exceptions import UnsupportedWorkflowError
from hera_local_runner.exceptions import WorkflowArgumentError
from hera_local_runner.executors import Executor
from hera_local_runner.executors import InProcessExecutor
from hera_local_runner.executors import SubprocessExecutor
from hera_local_runner.logging import logger
from hera_local_runner.results import Phase
from hera_local_runner.results import TaskResult
from hera_local_runner.results import WorkflowResult
from hera_local_runner.spec import Node
from hera_local_runner.spec import Plan
from hera_local_runner.spec import build_plan
from hera_local_runner.spec import load_spec

DEFAULT_MAX_PARALLEL = 4
MAX_RESULT_BYTES = 256 * 1024
"""Argo keeps at most the last 256 kB of a script's stdout as `outputs.result`."""


def validate(workflow: Any) -> list[Issue]:
    """Return the issues that prevent `workflow` from running locally.

    Args:
        workflow: A Hera `Workflow`, or an Argo Workflow manifest as a mapping.

    Returns:
        The issues found. An empty list means that the workflow can run.
    """
    _, issues = build_plan(load_spec(workflow))
    return issues


def run(
    workflow: Any,
    arguments: Mapping[str, Any] | None = None,
    *,
    executor: Literal["subprocess", "in-process"] | Executor = "subprocess",
    max_parallel: int = DEFAULT_MAX_PARALLEL,
    workdir: str | Path | None = None,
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
        max_parallel: The most tasks that run at the same time. Ready tasks start in name order.
        workdir: A directory to keep task files in. Each run gets a new subdirectory.
            When omitted, a temporary directory is used and deleted after the run.

    Returns:
        The phase of the workflow and the result of every task.

    Raises:
        UnsupportedWorkflowError: The workflow uses unsupported features or is invalid. No task has run.
        WorkflowArgumentError: The workflow parameters are unknown or missing. No task has run.
        ValueError: `max_parallel` is less than 1, or the executor name is unknown.
        TypeError: `workflow` is neither a Hera `Workflow` nor a mapping.
    """
    if max_parallel < 1:
        raise ValueError("max_parallel must be at least 1")
    plan, issues = build_plan(load_spec(workflow))
    if plan is None:
        raise UnsupportedWorkflowError(issues)
    parameters = _workflow_parameters(plan, arguments or {})
    entry_inputs = _entry_inputs(plan, parameters)
    task_executor = _make_executor(executor)
    limit = min(max_parallel, task_executor.max_parallel or max_parallel)

    if workdir is None:
        with tempfile.TemporaryDirectory(prefix="hera-local-") as temporary:
            return _Run(plan, parameters, entry_inputs, task_executor, limit, Path(temporary), keep=False).execute()
    root = Path(workdir)
    root.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix=f"{plan.entrypoint}-", dir=root))
    return _Run(plan, parameters, entry_inputs, task_executor, limit, run_dir, keep=True).execute()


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


def _entry_inputs(plan: Plan, parameters: Mapping[str, str]) -> dict[str, str]:
    """Bind entrypoint inputs from workflow parameters of the same name, as Argo does, then from defaults."""
    values: dict[str, str] = {}
    missing: list[str] = []
    for parameter in plan.entry_inputs:
        if parameter.name in parameters:
            values[parameter.name] = parameters[parameter.name]
        elif parameter.default is not None:
            values[parameter.name] = parameter.default
        else:
            missing.append(parameter.name)
    if missing:
        raise WorkflowArgumentError(
            f"entrypoint {plan.entrypoint!r} input(s) {', '.join(missing)} need a workflow parameter or a default"
        )
    return values


class _Run:
    def __init__(
        self,
        plan: Plan,
        parameters: dict[str, str],
        entry_inputs: dict[str, str],
        executor: Executor,
        max_parallel: int,
        run_dir: Path,
        *,
        keep: bool,
    ) -> None:
        self.plan = plan
        self.parameters = parameters
        self.entry_inputs = entry_inputs
        self.executor = executor
        self.max_parallel = max_parallel
        self.run_dir = run_dir
        self.keep = keep
        self.results: dict[str, TaskResult] = {}

    def execute(self) -> WorkflowResult:
        logger.info("running workflow entrypoint %r locally in %s", self.plan.entrypoint, self.run_dir)
        pending = dict(self.plan.nodes)
        running: dict[Future[TaskResult], str] = {}
        stop_scheduling = False
        with ThreadPoolExecutor(max_workers=self.max_parallel, thread_name_prefix="hera-local") as pool:
            try:
                while True:
                    self._omit_blocked(pending)
                    if not stop_scheduling:
                        for name in sorted(pending):
                            if len(running) >= self.max_parallel:
                                break
                            node = pending[name]
                            if all(self._succeeded(dependency) for dependency in node.dependencies):
                                del pending[name]
                                running[pool.submit(self._run_node, node)] = name
                    if not running:
                        break
                    done, _ = wait(running, return_when=FIRST_COMPLETED)
                    for future in done:
                        result = future.result()
                        del running[future]
                        self.results[result.name] = result
                        logger.info("task %r %s", result.name, result.phase.value.lower())
                        if result.phase is not Phase.SUCCEEDED and self.plan.fail_fast:
                            stop_scheduling = True
            except BaseException:
                self.executor.cancel()
                raise
        for name in sorted(pending):
            reason = "not started because another task failed (fail-fast)"
            self.results[name] = TaskResult(
                name=name, template=pending[name].template, phase=Phase.OMITTED, message=reason
            )

        tasks = {name: self.results[name] for name in self.plan.nodes}
        phase = Phase.SUCCEEDED if all(t.phase is Phase.SUCCEEDED for t in tasks.values()) else Phase.FAILED
        logger.info("workflow %s", phase.value.lower())
        return WorkflowResult(
            phase=phase,
            entrypoint=self.plan.entrypoint,
            parameters=dict(self.parameters),
            tasks=tasks,
            warnings=self._warnings(),
            run_dir=self.run_dir if self.keep else None,
        )

    def _succeeded(self, name: str) -> bool:
        result = self.results.get(name)
        return result is not None and result.phase is Phase.SUCCEEDED

    def _omit_blocked(self, pending: dict[str, Node]) -> None:
        """Mark pending nodes whose dependencies can no longer succeed, repeating until nothing changes."""
        changed = True
        while changed:
            changed = False
            for name in sorted(pending):
                node = pending[name]
                blocked = sorted(
                    dependency
                    for dependency in node.dependencies
                    if dependency in self.results and self.results[dependency].phase is not Phase.SUCCEEDED
                )
                if blocked:
                    message = f"dependencies did not succeed: {', '.join(blocked)}"
                    self.results[name] = TaskResult(
                        name=name, template=node.template, phase=Phase.OMITTED, message=message
                    )
                    del pending[name]
                    changed = True

    def _run_node(self, node: Node) -> TaskResult:
        script = self.plan.scripts[node.template]
        started = time.monotonic()
        try:
            context = self._context()
            arguments = {name: templating.substitute(value, context) for name, value in node.arguments.items()}
            inputs = {p.name: arguments[p.name] if p.name in arguments else str(p.default) for p in script.inputs}
            if script.entrypoint is not None:
                source = constructors.runner_source(script.entrypoint, inputs)
            else:
                source_values = {f"inputs.parameters.{name}": value for name, value in inputs.items()}
                source_values.update({f"workflow.parameters.{k}": v for k, v in self.parameters.items()})
                source = templating.substitute(script.source, source_values)
            outcome = self.executor.run(source, self.run_dir / node.name)
        except Exception as error:  # an internal error, not a task failure
            logger.exception("task %r could not run", node.name)
            return TaskResult(
                name=node.name,
                template=node.template,
                phase=Phase.ERROR,
                message=f"{type(error).__name__}: {error}",
                duration_seconds=time.monotonic() - started,
            )
        succeeded = outcome.exit_code == 0
        return TaskResult(
            name=node.name,
            template=node.template,
            phase=Phase.SUCCEEDED if succeeded else Phase.FAILED,
            inputs=inputs,
            result=_result(outcome.stdout) if succeeded else None,
            stdout=outcome.stdout,
            stderr=outcome.stderr,
            exit_code=outcome.exit_code,
            message=None if succeeded else f"exit code {outcome.exit_code}",
            duration_seconds=time.monotonic() - started,
        )

    def _context(self) -> dict[str, str]:
        context = {f"inputs.parameters.{k}": v for k, v in self.entry_inputs.items()}
        context.update({f"workflow.parameters.{k}": v for k, v in self.parameters.items()})
        for name, result in self.results.items():
            if result.result is not None:
                context[f"{self.plan.reference_prefix}.{name}.outputs.result"] = result.result
        return context

    def _warnings(self) -> tuple[str, ...]:
        host = f"host Python {platform.python_version()} ({sys.executable})"
        warnings = []
        for name in sorted({node.template for node in self.plan.nodes.values()}):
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
