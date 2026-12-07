# Running workflows

## Run a workflow

Pass a Hera `Workflow` to `run()`.
You can also pass the Argo manifest that Hera builds, which is the dictionary that `workflow.to_dict()` returns.

```python
from hera_local_runner import run

result = run(workflow)
```

`run()` returns a `WorkflowResult` when the workflow finishes, whether it succeeds or fails.
It does not contact an Argo server or the Kubernetes API.

## Check a workflow without running it

`validate()` combines local runner checks, static Argo checks, and static Kubernetes metadata checks.
Each `Issue.source` is `local`, `argo`, or `kubernetes`; `Issue.check` identifies the check group within that source.
An empty list means the selected checks passed, not that Argo or a live Kubernetes cluster will accept or run the Workflow.

```python
from hera_local_runner import ValidationSettings, validate

settings = ValidationSettings(variables=False, kubernetes_metadata=False)
for issue in validate(workflow, validation=settings):
    print(issue.source, issue.check, issue)
```

All check groups are enabled by default.
Use a [`ValidationSettings`](../api/validation.md) object to disable selected Argo groups or the Kubernetes metadata group.
These settings never disable the local runner's mandatory supported-feature checks.

`validate_argo()` runs only the offline Argo checks.
`validate_kubernetes()` runs only the offline Kubernetes `ObjectMeta` checks for names, generated-name prefixes, namespaces, labels, and annotations.
Both functions accept an Argo Workflow manifest mapping and are available from `hera_local_runner.validation`.

`run()` applies the local, Argo, and Kubernetes checks before any task starts.
If any check fails, `run()` raises `UnsupportedWorkflowError`, and its `issues` attribute holds the findings.

The local capability check follows templates reached from the entrypoint.
The Argo validator inspects all inline templates in the Workflow.
The Kubernetes validator checks only common object metadata constraints.
None of these checks resolves external templates or reproduces cluster-specific admission rules.

## Workflow arguments

The second argument to `run()` sets workflow parameters.
These values replace the values in the workflow's own `arguments`.

```python
result = run(workflow, {"start": 5, "names": ["a", "b"]})
```

Argo stores every parameter as a string.
The runner keeps strings unchanged and JSON-encodes other values, as Hera does: `5` becomes `"5"` and `["a", "b"]` becomes `'["a", "b"]'`.

`run()` raises `WorkflowArgumentError` before any task runs when:

- an argument names a parameter that the workflow does not declare, or
- a declared parameter has no value in the workflow and no value in the arguments.

When the entrypoint template declares inputs, each input takes the workflow parameter with the same name, or else its default.
This is how Argo passes workflow arguments to the entrypoint.

## Results

`WorkflowResult.phase` is `Phase.SUCCEEDED` only when every task succeeds.
`result.succeeded` is a shortcut for that check, and `result.failed_tasks` lists the tasks that failed or had an error.

`result.tasks` maps each task or step name to a `TaskResult`.
A task inside a nested DAG or Steps template has a dotted name, such as `double.first`; see [nested templates](supported-features.md#nested-templates).

```python
task = result.tasks["second"]
task.phase  # Phase.SUCCEEDED
task.inputs  # {"a": "6", "b": "1"}, after substitution and defaults
task.result  # "7", the task's stdout without the trailing newline
task.stdout, task.stderr, task.exit_code, task.duration_seconds
```

`task.result` is the task's stdout with one trailing newline removed, as in Argo.
Other whitespace stays.
Like Argo, the runner keeps only the last 256 kB of the result and logs a warning when it cuts the output.
`task.stdout` always holds the complete output.

A task has one of four phases:

| Phase | Meaning |
| --- | --- |
| `Succeeded` | The task's script exited with code 0. |
| `Failed` | The task's script exited with a code other than 0. |
| `Error` | The runner could not start the task. `message` holds the cause. |
| `Omitted` | The task did not run because a dependency did not succeed, or because another task failed and the DAG is fail-fast. `message` holds the reason. |

A task that runs a DAG or Steps template is `Succeeded` when all of its tasks succeed, and `Failed` otherwise.
It has no `result`, `stdout`, or `exit_code`.
`result.failed_tasks` lists it together with the task inside it that failed.

`result.warnings` lists the differences between the local run and Argo.
Each template that ran has a warning that names the image it declares and the host Python that ran it instead.

## Choose an executor

| Executor | Use it for | Parallel tasks | Can stop a running task |
| --- | --- | --- | --- |
| `"subprocess"` (default) | Normal runs and CI | Yes | Yes |
| `"in-process"` | Fast tests and debugging with breakpoints | No | No |

```python
result = run(workflow, executor="in-process")
```

The subprocess executor runs each task in its own Python process.
If you press Ctrl-C during a run, the runner stops the running task processes and raises `KeyboardInterrupt` again.

The in-process executor runs tasks one at a time in your Python interpreter.
It writes each script to a file, so tracebacks and debuggers show the script lines.

You can also pass your own executor object; see [`Executor`](../api/executors.md#hera_local_runner.executors.Executor).

## Limit parallel tasks

`max_parallel` sets the largest number of tasks that run at the same time.
The default is 4.
The in-process executor always runs one task at a time.

The limit counts the tasks of nested templates together with the tasks of the entrypoint.
When more tasks are ready than `max_parallel` allows, the ready tasks start in name order, using dotted names for nested tasks.
With `max_parallel=1`, the order of a run is the same every time.

## Keep task files

By default, the runner uses a temporary directory and deletes it after the run.
Pass `workdir` to keep the files:

```python
result = run(workflow, workdir="runs")
print(result.run_dir)  # runs/main-k3j2x9a1
```

Each run gets a new directory under `workdir`.
It holds one directory per task, named after the task.
The directories of a nested template's tasks are inside the directory of the task that called the template, for example `double/first`.
Each task directory holds the `script.py` that ran and is the task's working directory, so files that a task writes with relative paths stay there.
For a runner-constructor script, the directory also holds `inputs.json`, the input parameters that the task received.

## Logging

The runner logs task progress to the `hera_local_runner` logger at INFO level.
The library does not configure logging; call `hera_local_runner.logging.config.configure_logging()` or configure the logger in your application.

## Errors

| Exception | Raised when |
| --- | --- |
| `UnsupportedWorkflowError` | The workflow uses an unsupported feature or is invalid. No task has run. |
| `WorkflowArgumentError` | A workflow argument is unknown or a parameter has no value. No task has run. |
| `ValueError` | `max_parallel` is less than 1, or the executor name is unknown. |
| `TypeError` | The workflow is neither a Hera `Workflow` nor a mapping. |

`UnsupportedWorkflowError` and `WorkflowArgumentError` are subclasses of `LocalRunnerError`.
A task that fails does not raise an exception; check `result.phase`.
