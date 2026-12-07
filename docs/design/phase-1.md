# Phase 1 notes

This page records design decisions for the Phase 1 scope in the [PRD](prd.md).
It is a working log, not a compatibility commitment.

## Decision: nested DAG and Steps templates

Decided 2026-12-06.

A DAG task or a step can run another DAG or Steps template.
The decisions follow the Argo controller (`workflow/controller/dag.go` and its `dag` package), which runs each DAG invocation as a separate walk over its own tasks.

### Plan

- The plan holds each DAG and Steps template once, as a `GraphTemplate` with its own inputs, nodes, reference prefix, and fail-fast setting.
  A task that calls a template refers to it by name, so a template that two tasks call is checked once.
- Task and step names, `{{tasks.<name>}}`, `{{steps.<name>}}`, and `{{inputs.parameters.<name>}}` are scoped to the template that holds them, as in Argo.
- A call binds its arguments to the template's inputs with the same rules as a script call: every input without a default needs an argument, and an argument needs a declared input.
- The checker follows calls depth-first and keeps the chain of DAG and Steps templates that leads to each one.
  A call to a template that is already in the chain is template recursion, and the checker reports it at the calling task.
  Argo allows recursion and ends it with `when`.
  Revisit this rule with `when` in Phase 2.

### `outputs.result` of a nested template

Argo adds `outputs.result` to the scope of a task only when its template has an output: a script, a container, or a similar template.
A DAG or Steps template has none.
The runner rejects `{{tasks.<name>.outputs.result}}` and `{{steps.<name>.outputs.result}}` for a task that runs a DAG or Steps template, with a message that output parameters are planned for Phase 3.
It does not invent a value, such as the result of the last task.

### Scheduling and failure

- At run time, each call opens a scope with its own pending tasks, results, and fail-fast state.
  One scheduler and one thread pool serve all scopes, so `max_parallel` counts script tasks across the workflow.
  Opening a scope does not use a slot, so a waiting parent cannot block its own children.
- `failFast` applies per DAG, as in Argo, where each walk looks up its nodes by its own boundary.
  A failure in a nested DAG stops new tasks in that DAG only.
  Tasks in the parent and in sibling nested templates keep running.
- When a scope has no running or startable tasks, the calling task finishes.
  It is `Succeeded` when every task in the scope succeeded, and `Failed` otherwise.
  The parent then applies its own `failFast` or Steps group rule, so a failure moves up one level at a time.
- Argo reports the phase of the failed child, which can be `Error`.
  The runner reports `Failed` for a nested template whose child had an `Error`, and the child keeps its `Error` phase.
  `Error` in the runner means an internal error, not an Argo pod error, so this difference does not hide a task failure.

### Names and run directories

- Argo names a DAG child node `<boundary>.<task>` and a Steps child node `<boundary>[<group>].<step>`.
  The runner uses the dotted path of calls without the workflow name or group index, for example `double.first`.
  Task names cannot contain dots, so a path is not ambiguous.
- `WorkflowResult.tasks` is flat and keyed by that path.
  It holds a result for the calling task too, followed by the results inside it.
- A nested task runs in `<run dir>/<call>/<task>`, so files from two calls of one template do not mix.

## Open questions

None.

## Phase 1 implementation closeout

Phase 1 implementation is complete based on the acceptance audit. The documented Python task feature set covers sequential, independent-parallel, and diamond DAGs; Steps ordering; task dependencies and results; bounded concurrency; failure reporting; and preflight rejection of unsupported script forms and loops.

Verification: `uv run --group dev pytest -q tests/unit/local_runner/test_spec.py tests/unit/local_runner/test_runner.py tests/integration/local_runner/test_runner.py` passed (129 tests).

The integration suite also runs selected Hera upstream examples for a Script-backed diamond DAG, task-result passing, nested DAGs, and nested Steps through both local executors. Each fixture links to a source pinned at a Hera commit. Hera's own `tests/test_examples.py` checks generated YAML against snapshots; it does not execute these workflows. These extension tests exercise local workflow execution.

These published examples provide representative coverage, not customer-workflow validation. No user-owned workflows are available, so that validation remains deferred. This closeout does not claim Argo-version conformance or release readiness.
