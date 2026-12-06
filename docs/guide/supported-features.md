# Supported features

The runner accepts the Argo fields and variables listed on this page.
It reports every other field as unsupported, with its location in the manifest, and it does not run the workflow.
It never ignores a field without telling you.

## Summary

| Feature | Status |
| --- | --- |
| DAG, Steps, or Script entrypoint | Supported |
| Inline Python Script templates | Supported |
| `depends` with task names joined by `&&` | Supported |
| `dependencies` list | Supported |
| DAG `failFast` | Supported |
| Workflow arguments, input parameters, and input defaults | Supported |
| `outputs.result` passed between tasks and steps | Supported |
| DAG or Steps templates called from a DAG or Steps template | Not yet |
| Hera runner-constructor scripts (`@script(constructor="runner")`) | Not yet |
| `depends` with `\|\|`, `!`, or result qualifiers such as `.Failed` | Phase 2 |
| `when`, expression tags (`{{=...}}`), `withItems`, `withParam` | Phase 2 |
| Retries, timeouts, exit handlers | Phase 2 |
| Output parameters, artifacts, volumes | Phase 3 |
| Container templates | Phase 3 |
| Resource, Suspend, HTTP, Data, ContainerSet, and plugin templates | Not supported |
| WorkflowTemplate, ClusterWorkflowTemplate, CronWorkflow | Not supported |

The phases refer to the feature phases in the [PRD](../design/prd.md).

## Accepted fields

| Object | Accepted fields |
| --- | --- |
| Workflow | `apiVersion`, `kind` (only `Workflow`), `metadata`, `spec` |
| `metadata` | `name`, `generateName`, `namespace`, `labels`, `annotations`; the runner does not use them |
| `spec` | `entrypoint`, `arguments`, `templates` |
| `spec.arguments.parameters[]` | `name`, `value`, `description` |
| Template | `name`, `inputs`, and exactly one of `dag`, `steps`, or `script`; a DAG template also accepts `failFast` |
| `inputs.parameters[]` | `name`, `default`, `description` |
| `script` | `image`, `command` (`["python"]` or `["python3"]`), `source` |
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
| `{{inputs.parameters.<name>}}` | Script source, and task arguments in the entrypoint | The template's input value |
| `{{workflow.parameters.<name>}}` | Script source and task arguments | The workflow parameter value |
| `{{tasks.<name>.outputs.result}}` | DAG task arguments | The stdout of an earlier task |
| `{{steps.<name>.outputs.result}}` | Step arguments | The stdout of a step in an earlier group |

A task can refer only to the result of a task that it depends on, directly or through other tasks.
A step can refer only to a step in an earlier group.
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

## Script templates

The runner supports Script templates that Hera builds with its default inline constructor.
A function decorated with `@script()` becomes a program that reads each input with `json.loads` and uses the raw string if that fails.
Whatever the program prints to stdout becomes the task's result.

An inline script cannot return a value.
Hera turns the function body into a program with a top-level `return`, which is a `SyntaxError`, so the task would also fail in Argo.
The runner rejects such a workflow before any task runs.
Print the value instead.
