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
| `depends` with task names joined by `&&` | Supported |
| `dependencies` list | Supported |
| DAG `failFast` | Supported |
| Workflow arguments, input parameters, and input defaults | Supported |
| `outputs.result` passed between tasks and steps | Supported |
| DAG or Steps templates called from a DAG or Steps template | Supported, without recursion |
| `outputs.result` of a task that runs a DAG or Steps template | Not available in Argo; output parameters are Phase 3 |
| `depends` with `\|\|`, `!`, or result qualifiers such as `.Failed` | Phase 2 |
| `when`, expression tags (`{{=...}}`), `withItems`, `withParam` | Phase 2 |
| Retries, timeouts, exit handlers | Phase 2 |
| Output parameters, artifacts, volumes, including Hera annotated outputs | Phase 3 |
| Container templates | Phase 3 |
| Resource, Suspend, HTTP, Data, ContainerSet, and plugin templates | Not supported |
| WorkflowTemplate, ClusterWorkflowTemplate, CronWorkflow | Not supported |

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
| DAG task | `name`, `template`, `arguments`, `depends`, `dependencies` |
| Step | `name`, `template`, `arguments` |
| `arguments.parameters[]` | `name`, `value`, `description` |

A task must pass a value for each input that has no default.
A task cannot pass an argument that its template does not declare as an input.

## Variables

The runner substitutes these `{{...}}` references.
Spaces inside the braces are allowed.

| Reference | Where | Value |
| --- | --- | --- |
| `{{inputs.parameters.<name>}}` | Script source, and task arguments in a DAG or Steps template | The input value of the template that holds the reference |
| `{{workflow.parameters.<name>}}` | Script source and task arguments | The workflow parameter value |
| `{{tasks.<name>.outputs.result}}` | DAG task arguments | The stdout of an earlier task |
| `{{steps.<name>.outputs.result}}` | Step arguments | The stdout of a step in an earlier group |

A task can refer only to the result of a task that it depends on, directly or through other tasks.
A step can refer only to a step in an earlier group.
A reference to a task or step means the one in the same template.
A task that runs a DAG or Steps template has no `outputs.result`, as in Argo, so the runner rejects a reference to it.
The runner rejects any other reference, such as `{{workflow.name}}` or `{{item}}`.

## Dependencies and failures

In a DAG, a task starts after all of its dependencies succeed.
`depends: "a && b"` and `dependencies: [a, b]` mean the same thing.
The runner rejects dependency cycles and references to tasks that do not exist.

When a DAG task fails, the next behavior depends on `failFast`:

- With `failFast: true`, the default, no new task starts.
  Tasks that are already running finish.
- With `failFast: false`, tasks that do not depend on the failed task continue to start.

In both cases, tasks that depend on the failed task are omitted and the workflow fails.

A Steps template runs its groups in order.
The steps in one group can run at the same time.
When a step fails, the other steps in its group finish, and the later groups do not run.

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
- When the nested template finishes with a failed or omitted task, the task that called it fails.
  The calling template then applies its own `failFast` or Steps group rule to that failure.

`max_parallel` counts the script tasks of all templates together.
A task that runs a nested template does not count, because only its script tasks run processes.

The runner rejects a template that calls itself, directly or through other templates.
Argo can end recursion with `when`, which is Phase 2, so locally the recursion would never end.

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
