# Supported features

The runner accepts only the Argo fields and variables listed on this page.
`Unsupported` identifies valid workflow constructs the local runner does not implement; malformed or schema-invalid values are rejected during validation, not treated as feature gaps.
`Supported subset` means only the exact forms, sources, and limits described here are accepted; it does not mean full Argo compatibility.
This page describes the runner's local behavior, not proof that a workflow behaves the same on Argo.

## Summary

| Feature | Supported | Details |
| --- | --- | --- |
| DAG, Steps, or Script entrypoint | Yes | The entrypoint must resolve to a supported DAG, Steps, or Python Script template. |
| Inline Python Script templates | Yes | Supports Hera's default inline constructor; printed stdout becomes the result. Inline scripts cannot return values. |
| Hera runner-constructor scripts | Subset | **Supported:** `@script(constructor="runner")`, parameter inputs, return values, and named parameter outputs using Hera's default output directory.<br>**Unsupported:** Custom output directories, other `args` or `source` forms, and extra environment variables. |
| DAG `depends` | Subset | **Supported:** Task names and `.Succeeded`, `.Failed`, `.Skipped`, `.Omitted`, or `.Errored`; `!` on one status term; `&&`, `||`, and parentheses (`&&` precedes `||`).<br>**Unsupported:** `!` on a grouped expression and operators other than `&&` and `||`. |
| `dependencies` list | Yes | A list such as `[a, b]` means `a && b`. |
| DAG `failFast` | Yes | Supports the boolean field; with `true`, pending tasks stop starting after a failure or error, while running tasks finish. |
| Workflow arguments and template inputs | Subset | **Supported:** Workflow parameters, template input parameters, and input defaults; required values must be supplied.<br>**Unsupported:** Fixed values on template inputs (`inputs.parameters[].value`). |
| `outputs.result` passed between tasks and steps | Yes | A Script task's stdout can be passed to dependent DAG tasks or later Steps groups. A task that runs a DAG or Steps template has no result. |
| Nested DAG or Steps templates | Subset | **Supported:** DAG or Steps templates may call DAG or Steps templates.<br>**Unsupported:** Recursive templates. |
| Nested DAG or Steps task `outputs.result` | No | Argo does not provide this result. Graph-level output parameter forwarding is not supported locally. |
| DAG Script task `when` | Subset | **Supported:** String `==` or `!=` comparisons against an earlier task result, DAG input, or declared workflow parameter; values may be quoted strings or unquoted tokens.<br>**Unsupported:** Regex comparisons such as `=~`, operators other than `==` and `!=`, and `when` on a task that calls a DAG or Steps template. |
| Steps Script task `when` | Subset | **Supported:** String `==` or `!=` comparisons against a prior step result, Steps input, workflow parameter, or fan-out item; values may be quoted strings or unquoted tokens.<br>**Unsupported:** Regex comparisons such as `=~`, operators other than `==` and `!=`, and `when` on a step that calls a DAG or Steps template. |
| Steps `withItems` | Subset | **Supported:** Explicit static lists of scalar values and objects with scalar fields.<br>**Unsupported:** Fan-out of DAG or Steps templates and nested arrays or objects. Dynamic lists belong in `withParam`; its supported sources are listed separately. |
| Steps `withSequence` | Subset | **Supported:** Static integer bounds or dynamic `count`, `start`, or `end` fields from prior step results, workflow parameters, or Steps inputs; exactly one of `count` or `end` and optional `start`; supported formats from those sources and static bounds; at most 10,000 items.<br>**Unsupported:** Fan-out of DAG or Steps templates, dynamic bounds or formats from other sources, format directives other than one `%d` or `%X` with optional width and zero-padding, and sequences over 10,000 items. |
| DAG `withItems` | Subset | **Supported:** Explicit static lists of supported scalar values and objects with supported scalar fields; dependent `.Succeeded`, `.AnySucceeded`, `.AllFailed`, `.Failed`, and `.Errored` aggregate across items.<br>**Unsupported:** Fan-out of DAG or Steps templates and nested item structures, including nested arrays or objects. Dynamic lists belong in `withParam`; its supported sources are listed separately. |
| DAG `withSequence` | Subset | **Supported:** Static bounds or dynamic integer `count`, `start`, or `end` fields from ancestor task results, workflow parameters, or DAG inputs, with exactly one of `count` or `end` and optional `start`; supported integer formatting; at most 10,000 items; listed dependent status conditions aggregate across items.<br>**Unsupported:** Fan-out of DAG or Steps templates, dynamic bounds or formats from other sources, format directives other than one `%d` or `%X` with optional width and zero-padding, and sequences over 10,000 items. |
| DAG `withParam` | Subset | **Supported:** Literal JSON arrays or arrays from a prior task result, workflow parameter, or DAG input; at most 10,000 supported scalar values or objects with supported scalar fields; listed dependent status conditions aggregate across items.<br>**Unsupported:** Fan-out of DAG or Steps templates, output-parameter or other Argo variable sources beyond those listed, nested item structures (nested arrays or objects and `null` values), and arrays over 10,000 items. Dynamic empty arrays succeed. |
| Steps `withParam` | Subset | **Supported:** Literal JSON arrays or arrays from a prior step result, Steps input, or workflow parameter; at most 10,000 supported scalar values or objects with supported scalar fields.<br>**Unsupported:** Fan-out of DAG or Steps templates, output-parameter or other Argo variable sources beyond those listed, nested arrays or objects, `null` items or fields, and arrays over 10,000 items. Dynamic empty arrays succeed. |
| DAG fan-out `depends` | Subset | **Supported:** `.Succeeded`, `.AnySucceeded`, `.AllFailed`, `.Failed`, and `.Errored` aggregate across items; `.Skipped` and `.Omitted` are accepted but never match.<br>**Unsupported:** Other status terms, `!` on grouped expressions, and operators other than `&&` and `||`. |
| DAG fan-out `when` | Subset | **Supported:** `{{item}}` or `{{item.<field>}}` compared with a quoted string or unquoted token using `==` or `!=`.<br>**Unsupported:** Regex comparisons such as `=~` and other operators. |
| Script retries | Subset | **Supported:** An explicit `retryStrategy.limit` from 0–10; `retryPolicy` `OnFailure` (default), `OnError`, or `Always`; bounded exponential backoff with a duration and at least one of `cap` or `maxDuration`; `factor` defaults to 1.<br>**Unsupported:** `retryStrategy.expression`, limits above 10, `OnTransientError`, and backoff without an explicit `cap` or `maxDuration`. |
| Script `activeDeadlineSeconds` | Subset | **Supported:** Positive integers; `SubprocessExecutor` enforces the deadline per attempt.<br>**Unsupported:** Executors without `run_with_timeout(...)` cannot run a task with this deadline. |
| Script `timeout` | Subset | **Supported:** Positive duration strings; bounds all attempts and is enforced by `SubprocessExecutor`.<br>**Unsupported:** Executors without `run_with_timeout(...)` cannot run a task with this timeout. |
| Script `pendingTimeout` | Subset | **Supported:** Positive duration strings; starts after dependencies and supported `when` conditions resolve, and fails a task still queued for an executor slot.<br>**Unsupported:** `pendingTimeout` on DAG or Steps templates. **Scope:** It does not bound dependency wait or script execution. |
| Direct expression tags | Subset | **Supported:** One supported variable reference per tag in inline Script sources or DAG/Steps task arguments; graph task arguments also accept prior task/step `.status` references.<br>**Unsupported:** Other expression forms, multiple references in one tag, and other locations. |
| Expression-tag string comparisons | Subset | **Supported:** Input or workflow parameters compared with a quoted string using `==` or `!=`; dot or quoted bracket notation; a whole tag as a DAG/Steps task `when`, or boolean substitution in Script sources and graph arguments.<br>**Unsupported:** Other references, operators, expression functions, escaped string literals, and non-string comparisons. |
| Workflow `onExit` | Subset | **Supported:** Script, DAG, or Steps handlers after entrypoint success, failure, or error; entrypoint graph `when` compares `workflow.status` with `Running`, and handlers with `Succeeded`, `Failed`, or `Error`; supported status interpolation and same-named workflow parameter/default inputs.<br>**Unsupported:** Other handler template kinds, workflow-status expressions outside those contexts, and other input bindings. |
| Task and step status conditions | Subset | **Supported:** DAG/Steps `when` compares prior `tasks.<name>.status` or `steps.<name>.status` with literal phases using `==` or `!=`; graph task arguments interpolate prior task/step status.<br>**Unsupported:** Other references, operators, and interpolation locations. |
| `continueOn` | Yes | Supports the boolean `failed` and `error` fields on DAG tasks and Steps steps; dependents proceed after the matching failure or error while the task retains its `Failed` or `Error` phase. |
| Workflow `activeDeadlineSeconds` | Subset | **Supported:** Positive integer; bounds entrypoint scripts only. `SubprocessExecutor` uses the shorter remaining workflow deadline or Script template `activeDeadlineSeconds`/`timeout`; onExit handlers ignore the workflow deadline but keep their own template deadlines.<br>**Unsupported:** A zero workflow deadline (Argo uses zero to terminate a running Workflow); executors without `run_with_timeout(...)` cannot run a task subject to this deadline. |
| Cancellation | Subset | **Supported:** `KeyboardInterrupt` calls `Executor.cancel()` and propagates; `run(..., cancel_event=event)` stops new tasks and retries, then raises `CancelledError`; `SubprocessExecutor` terminates active processes.<br>**Unsupported:** For `InProcessExecutor`, active Python code cannot be forcibly stopped, so cancellation waits for it to finish. |
| Other Argo expressions and variables | No | Expression functions such as `asInt()`, regex `when` comparisons using `=~`, and workflow metadata references such as `workflow.name` are not implemented. The runner's Script-only `timeout` and `pendingTimeout` fields are not accepted on DAG or Steps templates. |
| Local Script artifacts | Subset | **Supported:** File and directory snapshots passed between non-fan-out Python Script tasks in the same DAG or Steps scope. **Unsupported:** Graph artifact inputs and outputs, remote artifact locations, and cross-scope bindings. See [Pass files between tasks](usage.md#pass-files-between-tasks). |
| Script output parameters | Subset | **Supported:** Named UTF-8 outputs from inline files or Hera runner annotations; direct references from DAG/Steps task arguments.<br>**Unsupported:** Global or graph-level outputs, fan-out aggregates, and named output references in expressions, conditions, or loop sources. |
| Volumes | No | Kubernetes volumes are not reproduced locally. |
| Container templates | No | Currently unsupported; a Phase 3 candidate. |
| Resource, Suspend, HTTP, Data, ContainerSet, and plugin templates | No | These template types are not accepted. |
| WorkflowTemplate, ClusterWorkflowTemplate, and CronWorkflow | No | Only `Workflow` resources are accepted. |

## Execution boundary

The runner executes supported Script templates with the host Python.
The declared `script.image` does not select or start a container; the runner reports host Python in a warning for each template that runs.
The runner does not contact Argo or Kubernetes, and it does not reproduce container isolation, Kubernetes networking, volumes, identity, scheduling, or policy.
See [how it works](how-it-works.md) for the execution model.

`Not supported now; Phase 3 candidate` means the feature is not accepted by the current runner.
Phase labels refer to the PRD's proposed feature groups, not delivery commitments.
The local file handoff above is available now; it does not require or start a container runtime.

Capability checks run before any task starts.
`validate()` reports unsupported features, and `run()` raises `UnsupportedWorkflowError` with those findings.
Passing capability checks does not verify Argo or Kubernetes behavior.

For a DAG fan-out, `.Succeeded` matches when no item fails or errors; skipped and omitted items do not make the group fail.
`.Failed` matches when at least one item fails and no item errors; `.Errored` matches when at least one item errors.
`.AnySucceeded` matches if at least one item succeeds; `.AllFailed` matches only if every item fails.
Argo gives `Error` precedence over `Failed` for a mixed group, so `.Errored` is true and `.Failed` is false.

Dynamic `withSequence` bounds and format accept exact references to declared workflow parameters, inputs of the DAG or Steps template, or results of earlier Script tasks or steps.
In a DAG, a result source must be an ancestor task.
In Steps, it must be in an earlier group.
Use `count` or `end`, not both, and an optional `start`.
The bounds must be non-negative 64-bit integers.
The range is ascending and includes `end`; a dynamic `count` of zero creates a successful empty group.
The runner reports an `Error` before starting any item if a dynamic bound or format is invalid, or if the range exceeds 10,000 items.

Dynamic `withParam` accepts exact references to the same sources.
The resolved value must be a JSON array with at most 10,000 supported scalar values or objects with supported scalar fields.
Invalid JSON, unsupported values, or oversized arrays produce an `Error` before item tasks start; an empty dynamic array succeeds with no item tasks.

The phases refer to the feature phases in the [PRD](../../../design/prd.md).

## Accepted fields

| Object | Accepted fields |
| --- | --- |
| Workflow | `apiVersion`, `kind` (only `Workflow`), `metadata`, `spec` |
| `metadata` | `name`, `generateName`, `namespace`, `labels`, `annotations`; the runner does not use them |
| `spec` | `entrypoint`, `arguments`, `templates`, `onExit`, `activeDeadlineSeconds` |
| `spec.arguments.parameters[]` | `name`, `value`, `description` |
| Template | `name`, `inputs`, and exactly one of `dag`, `steps`, or `script`; Script templates also accept `outputs`, `activeDeadlineSeconds`, `timeout`, `pendingTimeout`, and `retryStrategy` |
| `inputs.parameters[]` | `name`, `default`, `description` |
| Script `inputs.artifacts[]`, `outputs.artifacts[]` | `name`, `path` |
| Script `outputs.parameters[]` | `name`, `description`, `valueFrom.path` |
| `script` | `image`, `command` (`["python"]` or `["python3"]`), `source`, and `args` for runner-constructor scripts only; `env` only for Hera's generated output directory |
| `dag` | `tasks`, `failFast` |
| DAG task | `name`, `template`, `arguments`, `depends`, `dependencies`, `when`, `withItems`, `withParam`, `withSequence`, `continueOn` |
| Step | `name`, `template`, `arguments`, `when`, `withItems`, `withParam`, `withSequence`, `continueOn` |
| `arguments.parameters[]` | `name`, `value`, `description` |
| DAG task or Step `arguments.artifacts[]` | `name`, `from` |

A task must pass a value for each input that has no default.
A task cannot pass an argument that its template does not declare as an input.

## Variables

The runner substitutes these `{{...}}` references.
Spaces inside the braces are allowed.

| Reference | Where | Value |
| --- | --- | --- |
| `{{inputs.parameters.<name>}}` | Script source, task arguments in a DAG or Steps template, or DAG/Steps `when` conditions | The input value of the template that holds the reference |
| `{{workflow.parameters.<name>}}` | Script source, task arguments, or DAG/Steps `when` conditions | The workflow parameter value |
| `{{tasks.<name>.outputs.result}}` | DAG task arguments, `withParam`, `withSequence` bounds, or a task-result `when` comparison | The stdout of an earlier task |
| `{{steps.<name>.outputs.result}}` | Step arguments, `withParam`, `withSequence` bounds, or a Step `when` condition in a later Steps group | The stdout of an earlier step |
| `{{tasks.<task>.outputs.parameters.<name>}}` | DAG task arguments | A named output of a Script ancestor in the same DAG |
| `{{steps.<step>.outputs.parameters.<name>}}` | Step arguments | A named output of a Script in an earlier group of the same Steps template |
| `{{item}}` or `{{item.<field>}}` | Arguments and `when` conditions in static DAG/Steps fan-outs, dynamic DAG `withParam`/`withSequence`, or dynamic Steps `withParam`/`withSequence` | The scalar item or its supported object field |

The runner supports exact string comparisons of the form `{{tasks.<name>.outputs.result}} == value` or `!= value` in DAG tasks, `{{steps.<name>.outputs.result}} == value` or `!= value` in Steps, and `{{workflow.parameters.<name>}}`, `{{inputs.parameters.<name>}}`, and fan-out item references using `==` or `!=` in `when`.
The value can be an unquoted token or a single- or double-quoted string.
The referenced task or step result must come from an earlier dependency; workflow and input parameters do not need a task dependency.

A task can refer only to the result of a task that it depends on, directly or through other tasks.
A step can refer only to a step in an earlier group.
A reference to a task or step means the one in the same template.
A task that runs a DAG or Steps template has no `outputs.result`, as in Argo, so the runner rejects a reference to it.
The runner supports `{{item}}` in arguments to script tasks or steps expanded by static DAG `withItems`, `withParam`, or `withSequence`, dynamic DAG `withParam`, and Steps `withItems`, `withParam`, or `withSequence`; strings are substituted as-is, while integers, booleans, finite floats, and objects are JSON-encoded.
For object items, `{{item.<key>}}` maps a matching field to a script argument; string fields pass as-is, while numeric and boolean fields are JSON-encoded.

## Dependencies and failures

In a DAG, the runner waits until every task named by `depends` has finished, then evaluates the condition.
The runner supports `.Succeeded`, `.Failed`, `.Skipped`, `.Omitted`, and `.Errored`, joined by `&&`, `||`, and parentheses; `!` negates one status term, not a parenthesized expression, and `&&` has higher precedence than `||`.
`dependencies: [a, b]` means `a && b`.

When a DAG task fails, the next behavior depends on `failFast`:

- With `failFast: true`, ordinary pending tasks do not start after a failure or error.
  Existing tasks that are running finish.
- With `failFast: false`, tasks that do not depend on the failed task continue to start.

Tasks whose dependency condition is false are omitted.
The workflow fails if any task fails or has an error.

After a task failure or error, a matching explicit `.Failed` or `.Errored` expression can start.
An explicit `.Errored` term matches a task in the runner's internal `Error` phase.
The runner can start unstarted prerequisites needed to evaluate a matching `||` expression.
This exception is a narrow local rule and does not claim Argo-version equivalence.

When a DAG task's `when` condition is false, it is `Skipped` and does not run.
A task whose `depends` condition does not match is `Omitted`; this includes a default dependency on a skipped task.
Explicit `.Skipped` and `.Omitted` terms can match those phases.

A Steps template runs its groups in order.
The steps in one group can run at the same time.
When a step fails, the other steps in its group finish, and the later groups do not run.

Static Steps `withItems` lists may mix supported scalar values and objects with supported scalar fields.
The runner expands each item into a separate task and substitutes `{{item}}` in its arguments.
The supported `withSequence` subset expands `start` through `end` inclusively, or emits `count` items beginning at `start` (default `0`).
Each sequence expands to at most 10,000 items.
Formatting supports one `%d` or `%X` directive, with optional width and zero-padding, in text that contains no other `%` characters.
Other formats and templated bounds are unsupported.
Static Steps `withParam` accepts literal JSON arrays of supported scalar values and objects with supported scalar fields.
The runner expands each array item into a separate task.
The result keys use `<step-name>[<zero-based-index>]`.

## Nested templates

A DAG task or a step can run another DAG or Steps template.
Each call runs the template's tasks again, with the call's arguments as the template's inputs.
A call must pass a value for each input that has no default, as for a script.

Names inside a nested template belong to that template.
In `result.tasks`, the runner names a nested task after the path of calls that leads to it, joined with dots, like Argo node names.
For example, if task `double` runs a DAG with task `first`, the result is `double.first`.
The task `double` also has its own result: its `inputs` are the values that it passed, and its `template` is the DAG it ran.

Each DAG applies its own `failFast` to its own tasks:

- A failure inside a nested DAG stops new tasks in that DAG only.
- When the nested template contains a failed or errored task, the task that called it fails.
  The calling template then applies its own `failFast` or Steps group rule to that failure.

`max_parallel` counts the script tasks of all templates together.
A task that runs a nested template does not count, because only its script tasks run processes.

The runner rejects recursive templates.

## Script templates

### Inline scripts

The runner supports Script templates that Hera builds with its default inline constructor.
A function decorated with `@script()` becomes a program that reads each input with `json.loads` and uses the raw string if that fails.
Whatever the program prints to stdout becomes the task's result.

An inline script cannot return a value.
Hera turns the function body into a program with a top-level `return`, which is a `SyntaxError`, so the task would also fail in Argo.
The runner rejects such a workflow before any task runs.
Print the value instead, or use the runner constructor.

### Runner-constructor scripts

A function decorated with `@script(constructor="runner")` runs through Hera's runner module, as it does in Argo.
The module parses each input with the function's type annotations, calls the function, and prints the return value.
A string prints as-is, and other values print as JSON.
A falsy return value, such as `0`, `""`, or `None`, prints nothing, so the result is empty.

The runner accepts `script.args` only in the form that Hera writes, `["-m", "hera.workflows.runner", "-e", "<module>:<function>"]`, with `script.source` set to `{{inputs.parameters}}`.

The task imports the function's module with the host Python.
When you pass a Hera `Workflow` that you built in the same process, the module is already loaded, and the runner adds its import directory to the task's import path.
Otherwise, the module must be importable from the host environment, for example as an installed package or through `PYTHONPATH`.

For annotated parameter returns or a Hera `Output` model, the runner uses Hera's serialization and redirects its generated output directory into the task workspace.
See [Pass named values between tasks](usage.md#pass-named-values-between-tasks).
