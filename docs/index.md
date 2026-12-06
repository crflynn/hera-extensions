# Hera Local Runner

Run a documented subset of Hera workflows locally without Argo or Kubernetes.

## Install

```sh
uv add hera-local-runner
```

## Example

```python
from hera.workflows import DAG, Workflow, script

from hera_local_runner import run


@script()
def add(a: int, b: int = 1):
    print(a + b)


with Workflow(generate_name="example-", entrypoint="main", arguments={"start": 1}) as workflow:
    with DAG(name="main"):
        first = add(name="first", arguments={"a": "{{workflow.parameters.start}}"})
        second = add(name="second", arguments={"a": first.result})
        first >> second

result = run(workflow, {"start": 5})
print(result.phase, result.tasks["second"].result)  # Succeeded 7
```

`run()` checks the workflow before any task runs.
It raises `UnsupportedWorkflowError` with the location of each unsupported field, and `validate()` returns the same issues without running anything.
No Argo server or Kubernetes API is contacted.

## How tasks run

Each Script task runs the Python program that Hera generates for Argo, with `{{...}}` values substituted.
The task's stdout becomes its `outputs.result`.
Tasks run with the host Python interpreter and environment, not the image the template declares; the result's `warnings` lists each difference.
Running a workflow runs its code on your machine, and the runner is not a security sandbox.

- `executor="subprocess"` (default) runs each task in its own process and can stop running tasks on interrupt.
- `executor="in-process"` runs tasks one at a time in the current interpreter, for fast tests and debugging.
  It cannot run tasks in parallel or stop a running task.

`max_parallel` (default 4) limits how many tasks run at the same time.
Pass `workdir` to keep each task's files; otherwise a temporary directory is deleted after the run.

## Supported subset

| Feature | Status |
| --- | --- |
| DAG and Steps entrypoints, or a Script entrypoint | Supported |
| Inline Python Script templates (`command: [python]`) | Supported |
| `depends` with task names joined by `&&`, and `dependencies` | Supported |
| DAG `failFast` | Supported |
| Workflow arguments, input parameters, and defaults | Supported |
| `{{inputs.parameters.*}}`, `{{workflow.parameters.*}}`, `{{tasks.*.outputs.result}}`, `{{steps.*.outputs.result}}` | Supported |
| Nested DAG or Steps templates | Not yet |
| `when`, expressions (`{{=...}}`), `withItems`, `withParam` | Phase 2 |
| Retries, timeouts, exit handlers | Phase 2 |
| Output parameters, artifacts, volumes | Phase 3 |
| Container templates and runner-constructor scripts | Not supported |
| Resource, Suspend, HTTP, Data, ContainerSet, and plugin templates | Not supported |

Any field outside this subset is reported as unsupported rather than ignored.
