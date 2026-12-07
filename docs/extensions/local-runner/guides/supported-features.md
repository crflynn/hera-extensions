# Supported features

The runner accepts the Argo fields and variables listed on this page.
It reports every other field as unsupported, with its location in the manifest, and it does not run the workflow.
It never ignores a field without telling you.

## Summary

| Feature | Status |
| --- | --- |
| DAG, Steps, or Script entrypoint | Supported |
| Inline Python Script templates | Supported |
| Hera runner-constructor scripts (`@script(constructor="runner")`) with parameter inputs and return values | Supported |
| DAG `depends` with task names, `.Succeeded`/`.Failed`/`.Skipped`/`.Omitted`, `!` on one status term, `&&`, `||`, and parentheses | Supported subset |
| `dependencies` list | Supported |
| DAG `failFast` | Supported |
| Workflow arguments, input parameters, and input defaults | Supported |
| `outputs.result` passed between tasks and steps | Supported |
| DAG or Steps templates called from a DAG or Steps template | Supported, without recursion |
| `outputs.result` of a task that runs a DAG or Steps template | Not available in Argo; output parameters are Phase 3 |
| DAG Script task `when` comparing a task result, DAG input, or declared workflow parameter to a string literal with `==` or `!=` | Supported subset |
| Steps Script task `when` comparisons on a prior step result, Steps input, workflow parameter, or fan-out item using `==` or `!=` | Supported subset |
| Steps `withItems` over static lists that may mix supported scalar values and objects with supported scalar fields | Supported subset |
| Steps `withSequence` with static integer bounds or up to two dynamic integer fields (`count`, `start`, or `end`) from any combination of prior step results, declared workflow parameters, or Steps inputs; exactly one of `count` or `end` is required, and `start` is optional; the format may also be dynamic from those sources or static bounds may use a dynamic format from a prior step result, declared workflow parameter, or Steps input using supported formatting; at most 10,000 items | Supported subset |
| DAG `withItems` over non-empty static lists of supported values; dependent `.Succeeded`, `.AnySucceeded`, `.AllFailed`, `.Failed`, and `.Errored` conditions aggregate across items | Supported subset |
| DAG `withSequence` with non-empty static bounds, supported integer formatting, and at most 10,000 items, or one or two dynamic integer fields (`count`, `start`, or `end`) from ancestor task results, declared workflow parameters, or DAG inputs with valid `count`/`end` combinations, optionally with a dynamic format from any of those sources, or static bounds with a dynamic format from a declared workflow parameter, ancestor task result, or DAG input using supported formatting, with at most 10,000 items; dependent `.Succeeded`, `.AnySucceeded`, `.AllFailed`, `.Failed`, and `.Errored` conditions aggregate across items | Supported subset |
| DAG `withParam` over non-empty literal JSON arrays of supported values, a prior task's JSON-array result, a declared workflow parameter, or a declared DAG input, with at most 10,000 supported items; dependent `.Succeeded`, `.AnySucceeded`, `.AllFailed`, `.Failed`, and `.Errored` conditions aggregate across items | Supported subset |
| Steps `withParam` over literal JSON arrays of supported values, a prior step's JSON-array result, a declared Steps input, or a declared workflow parameter, with at most 10,000 supported items | Supported subset |
| DAG fan-out `depends` for `.Succeeded`, `.AnySucceeded`, `.AllFailed`, `.Failed`, and `.Errored`; `.Skipped` and `.Omitted` group conditions are accepted but never match because task-group phase ignores skipped and omitted items | Supported subset |
| DAG fan-out `when` comparisons on `{{item}}` or `{{item.<field>}}` using `==` or `!=` | Supported subset |
| Script template `retryStrategy.limit` explicitly set to 0–10, with `retryPolicy` `OnFailure` (default), `OnError`, or `Always`; bounded exponential `backoff` uses a duration and at least one of `cap` or `maxDuration`, and `factor` defaults to 1; `OnTransientError` is unsupported | Supported subset |
| Script template positive integer `activeDeadlineSeconds`; `SubprocessExecutor` enforces it per attempt and reports a timeout as a failed task; executors without timeout support return `Error` before task execution | Supported subset |
| Script template positive duration-string `timeout` bounds the task across its attempts; `SubprocessExecutor` enforces it and reports a timeout as a failed task; executors without timeout support return `Error` before task execution | Supported subset |
| Script template positive duration-string `pendingTimeout` fails a task that remains pending while waiting for an executor slot; it does not bound script execution | Supported subset |
| Direct expression tags containing one supported variable reference in inline Script sources or DAG/Steps task arguments, including prior task/step `.status` references in graph task arguments | Supported subset |
| Expression tags that compare an input or workflow parameter with a quoted string using `==` or `!=`; use dot notation or quoted bracket notation, such as `{{=inputs.parameters['may-contain-quotes'] == 'example'}}`. A whole tag can serve as a DAG task or Steps `when` condition; in inline Script sources and graph task arguments, the tag substitutes `true` or `false`. Comparisons do not coerce types; string literals cannot contain escapes or line breaks | Supported subset |
| Workflow `onExit` handlers use supported Script, DAG, or Steps templates after entrypoint success, failure, or error; entrypoint DAG and Steps `when` conditions may compare `{{workflow.status}}` with `Running`; onExit DAG and Steps `when` conditions may compare it with `Succeeded`, `Failed`, or `Error`; DAG and Steps task arguments interpolate `{{workflow.status}}` as `Running` in the entrypoint and as the final status in onExit handlers; inline Script sources interpolate the current status; handler inputs also bind from same-named workflow parameters or their defaults | Supported subset |
| DAG and Steps `when` conditions compare prior `tasks.<name>.status` or `steps.<name>.status` with literal phases using `==` or `!=`; graph task arguments interpolate the status of prior tasks or steps | Supported subset |
| DAG tasks and Steps steps accept boolean `continueOn.failed` and `continueOn.error`; dependents proceed after the matching failure or error while retaining the task's `Failed` or `Error` phase | Supported subset |
| Workflow `spec.activeDeadlineSeconds` as a positive integer bounds entrypoint scripts; `SubprocessExecutor` applies the shortest of the remaining workflow deadline and a Script template's `activeDeadlineSeconds` or `timeout`; onExit handlers ignore the workflow deadline, but keep their own template deadlines; executors without timeout support return `Error` before a timed task starts | Supported subset |
| `KeyboardInterrupt` and `run(..., cancel_event=threading.Event())` call `Executor.cancel()`; a set event raises `concurrent.futures.CancelledError` and stops new tasks; `SubprocessExecutor` terminates active processes; `InProcessExecutor` cannot stop running Python code and waits for it to finish | Supported subset |
| DAG `depends` statuses other than `.Succeeded`, `.AnySucceeded`, `.AllFailed`, `.Failed`, `.Skipped`, `.Omitted`, and `.Errored`; bound sources other than ancestor task results, declared workflow parameters, or declared DAG inputs; DAG `withParam` sources other than a prior task result, declared workflow parameter, or declared DAG input; dynamic Steps `withParam` sources other than a prior step result, declared input, or declared workflow parameter; workflow.status references outside inline Script sources, graph task arguments, and entrypoint/onExit DAG/Steps `when` conditions; other expression functions, operators, or tag locations; other `when` sources or forms; DAG/Steps template `timeout` and `pendingTimeout` | Phase 2 |
| Output parameters, artifacts, volumes, including Hera annotated outputs | Phase 3 |
| Container templates | Phase 3 |
| Resource, Suspend, HTTP, Data, ContainerSet, and plugin templates | Not supported |
| WorkflowTemplate, ClusterWorkflowTemplate, CronWorkflow | Not supported |

For a DAG fan-out, `.Succeeded` matches when no item fails or errors; skipped and omitted items do not make the group fail.
`.Failed` matches when at least one item fails and no item errors; `.Errored` matches when at least one item errors.
`.AnySucceeded` matches if at least one item succeeds; `.AllFailed` matches only if every item fails.
Argo gives `Error` precedence over `Failed` for a mixed group, so `.Errored` is true and `.Failed` is false.

Dynamic DAG `withSequence` accepts exactly one of `count`, `start`, or `end` as an exact `{{tasks.<name>.outputs.result}}` reference to an ancestor Script task.
The other sequence fields must be static; dynamic `format` values are unsupported.
Results must be non-negative 64-bit integers, and the expanded sequence must contain at most 10,000 items; invalid or oversized values produce an `Error` before item tasks start.
`start` and `end` use an ascending inclusive range; a zero count creates a successful empty group.

Dynamic Steps `withSequence` accepts exactly one of `count`, `start`, or `end` as an exact `{{steps.<name>.outputs.result}}` reference to a step in a prior group.
The other sequence fields must be static; dynamic `format` values are unsupported.
Results must be non-negative 64-bit integers, and the expanded sequence must contain at most 10,000 items; invalid or oversized values produce an `Error` before item steps start.
`start` and `end` use an ascending inclusive range; a zero count creates a successful empty group.

Dynamic Steps `withParam` accepts an exact `{{steps.<name>.outputs.result}}` reference to a step in a prior group.
The result must be a JSON array of supported scalar values or objects with supported scalar fields, with at most 10,000 items.
Invalid JSON, unsupported values, or oversized arrays produce an `Error` before item steps start; an empty array succeeds with no item steps.

The phases refer to the feature phases in the [PRD](../../../design/prd.md).

## Accepted fields

| Object | Accepted fields |
| --- | --- |
| Workflow | `apiVersion`, `kind` (only `Workflow`), `metadata`, `spec` |
| `metadata` | `name`, `generateName`, `namespace`, `labels`, `annotations`; the runner does not use them |
| `spec` | `entrypoint`, `arguments`, `templates` |
| `spec.arguments.parameters[]` | `name`, `value`, `description` |
| Template | `name`, `inputs`, and exactly one of `dag`, `steps`, or `script`; a DAG template also accepts `failFast` |
| `inputs.parameters[]` | `name`, `default`, `description` |
| `script` | `image`, `command` (`["python"]` or `["python3"]`), `source`, and `args` for runner-constructor scripts only |
| `dag` | `tasks`, `failFast` |
| DAG task | `name`, `template`, `arguments`, `depends`, `dependencies`, `when`, `withItems`, `withParam`, `withSequence` |
| Step | `name`, `template`, `arguments`, `withItems`, `withParam`, `withSequence` |
| `arguments.parameters[]` | `name`, `value`, `description` |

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

Annotated outputs, such as a return type of `Annotated[int, Parameter(name="value")]`, are not supported yet.
Hera writes `outputs` and `script.env` for them, and the runner reports both fields.
