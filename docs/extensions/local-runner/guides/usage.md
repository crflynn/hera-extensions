# Running workflows

## Run a workflow

Pass a Hera `Workflow`, `WorkflowTemplate`, `ClusterWorkflowTemplate`, or `CronWorkflow` to `run()`.
You can also pass the corresponding Argo manifest as a dictionary, or pass a Hera Extensions `CronWorkflowTemplate` object directly.
Template definitions need an `entrypoint`; the runner does not choose a task from a template library.

```python
from hera_extensions.local_runner import run

result = run(workflow)
```

`run()` returns a `WorkflowResult` when the workflow finishes, whether it succeeds or fails.
It does not contact an Argo server or the Kubernetes API.

### Run a cron definition once

`run(cron)` runs the embedded workflow once immediately.
It does not evaluate cron schedules, suspension, scheduling conditions, or concurrency policies.

If `cron` uses `spec.workflowSpec.workflowTemplateRef`, supply the referenced Hera object or manifest explicitly:

```python
from hera_extensions.local_runner import run, validate

issues = validate(cron, workflow_template=template)
if not issues:
    result = run(cron, workflow_template=template, arguments={"message": "local"})
```

The reference must match the template's name and kind, and the namespaces must agree if both namespaced resources specify one.
Cron arguments with literal values override matching template values; `run(arguments=...)` takes precedence over both.
The runner resolves only this whole-workflow reference, not `workflowTemplateRef` on a plain `Workflow` or task-level `templateRef`.

For a `CronWorkflowTemplate` object, the runner uses the same workflow definition that would become the `WorkflowTemplate` in its YAML output.
The runner does not render Helm expressions; use concrete values or pass the rendered manifests as dictionaries.

## Cancel a running workflow

Pass a `threading.Event` as `cancel_event` and set it from another thread to cancel a run.
`run()` stops scheduling new tasks and retry attempts, calls `Executor.cancel()`, and raises `concurrent.futures.CancelledError`.
`SubprocessExecutor` terminates active processes.
`InProcessExecutor` cannot stop running Python code, so it waits for active tasks to finish.
The Docker runtime stops the Docker command and removes its task container.
`KeyboardInterrupt` also calls `Executor.cancel()` and propagates.

```python
from concurrent.futures import CancelledError
from threading import Event

cancel_event = Event()
try:
    run(workflow, cancel_event=cancel_event)
except CancelledError:
    print("workflow cancelled")
```

Another thread can call `cancel_event.set()` while `run()` is active.

## Validate a workflow without running it

`hera_extensions.local_runner.validate()` combines local runner capability checks with static Argo and Kubernetes metadata checks.
Each `Issue.source` is `local`, `argo`, or `kubernetes`; `Issue.check` identifies the check group within that source.
An empty list means the selected checks passed and the runner supports the workflow.
It accepts the same input kinds and `workflow_template=` option as `run()`; it checks the workflow that would run, not the cron schedule or the original definition as a Kubernetes resource.

```python
from hera_extensions.local_runner import validate
from hera_extensions.validation import ValidationSettings

settings = ValidationSettings(variables=False, kubernetes_metadata=False)
for issue in validate(workflow, validation=settings):
    print(issue.source, issue.check, issue)
```

All configurable check groups are enabled by default.
`ValidationSettings` can disable Argo and Kubernetes groups, but it cannot disable required local-runner capability checks.
For static Argo and Kubernetes checks without runner capability checks, see the [Validation extension](../../validation/).
Pass `container_runtime="docker"` to validate Container templates without contacting Docker or pulling an image.

`run()` applies the same checks before any task starts.
If any check fails, `run()` raises `UnsupportedWorkflowError`, and its `issues` attribute holds the findings.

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

`WorkflowResult.phase` is `Phase.SUCCEEDED` when no task failed or had an error.
Skipped and omitted tasks do not fail the workflow.
`result.succeeded` is a shortcut for that check, and `result.failed_tasks` lists the tasks that failed or had an error.

`result.tasks` maps each task or step name to a `TaskResult`.
A task inside a nested DAG or Steps template has a dotted name, such as `double.first`; see [nested templates](supported-features.md#nested-templates).
Expanded `withItems` step results use `<step-name>[<zero-based-index>]` keys.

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

A task has one of five terminal phases:

| Phase | Meaning |
| --- | --- |
| `Succeeded` | The task's command exited with code 0 and the runner collected all declared outputs. |
| `Failed` | The command exited nonzero or exceeded its deadline. |
| `Error` | The runner could not execute the task or collect its declared outputs. `message` holds the cause. |
| `Skipped` | Its supported `when` condition did not match, so the task did not run. |
| `Omitted` | Its `depends` condition did not match, a dependency did not succeed, or another task failed and the DAG is fail-fast. `message` holds the reason. |

A task that runs a DAG or Steps template is `Succeeded` when no child task failed or had an error, and `Failed` otherwise.
Skipped and omitted child tasks do not fail the nested template.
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
If you press Ctrl-C during a run, the runner stops the running task processes, interrupts retry backoff, and raises `KeyboardInterrupt` again.

The in-process executor runs tasks one at a time in your Python interpreter.
It writes each script to a file, so tracebacks and debuggers show the script lines.

You can also pass your own executor object; see [`Executor`](../api/executors.md#hera_extensions.local_runner.executors.Executor).

The subprocess executor enforces Script template `activeDeadlineSeconds` per attempt, Script template `timeout` across the task's retries, and Workflow-level `activeDeadlineSeconds` for entrypoint tasks.
The in-process executor cannot enforce these deadlines.
A custom executor must implement `run_with_timeout(...)`; see [Executors](../api/executors.md).

## Run container tasks with Docker

Set `container_runtime="docker"` to run supported Container templates.
This needs a Docker CLI and a local Unix-socket Docker daemon running Linux containers.
Script templates still use the selected host Python executor; `script.image` does not start a container.

```python
result = run(workflow, container_runtime="docker")
```

Declare an image and an explicit command list on each Container template.
The runner passes `command` and `args` as argument vectors, without adding a shell.
Docker pulls missing images automatically and uses cached images when present.
Pulls can contact the registry using the Docker client's configured credentials; pin an image digest for reproducible runs.
A pull error reports `Error` without starting the task.

The runner binds only the task's working directory from the host, at `/workspace`, and uses it as the container's working directory.
It runs the command as the caller's numeric UID and GID, disables task networking, and does not forward host environment variables.
The runner does not expose the Docker socket, support arbitrary mounts, or reproduce Kubernetes volumes.
Use trusted workflow code and images; the local runner is not a security sandbox.

Task timeouts cover pulling the image, transferring absolute-path artifacts, and running the container.
The runner removes task containers and their anonymous volumes after each attempt, including failure, timeout, and cancellation; it does not remove images.
Cleanup can fail if Docker becomes unavailable.
`workdir` still controls whether the host task files and artifact snapshots are retained.

## Limit parallel tasks

`max_parallel` sets the largest number of tasks that run at the same time.
The default is 4.
The in-process executor always runs one task at a time.

The limit counts the tasks of nested templates together with the tasks of the entrypoint.
When more tasks are ready than `max_parallel` allows, the ready tasks start in name order, using dotted names for nested tasks.
With `max_parallel=1`, the order of a run is the same every time.

## Pass named values between tasks

Use `Annotated[..., Parameter(name="value")]` on a Hera runner-constructor return, or declare fields on a Hera `Output` model.
The runner accepts Hera's default generated output directory and redirects it to `.hera-outputs` inside the task directory.
It does not use the manifest's `/tmp/hera-outputs` path on the host.
For an inline Script or Container, declare `outputs.parameters[].valueFrom.path` relative to the task directory and write the value to that file.

Bind a consumer's argument to `{{tasks.build.outputs.parameters.value}}` in a DAG or `{{steps.build.outputs.parameters.value}}` in Steps.
With Hera's Python API, use `producer.get_parameter("value")` in the consumer's `arguments`.
The producer must be an existing DAG ancestor or a step in an earlier group of the same template.
Named outputs do not create dependencies.

`TaskResult.output_parameters` maps names to text, separate from stdout in `TaskResult.result`.
Hera serialization keeps strings as text and JSON-encodes other types; Hera runner consumers can parse that text using their own input annotations.
Each file must be UTF-8 and at most 256 KiB, and the runner removes exactly one trailing newline.
If collection fails, the task is `Error` and publishes no named parameters or artifacts.
The values remain in the result after temporary workspace cleanup; `workdir` also retains the files.

### Forward a named value out of a nested DAG or Steps template

Declare a parameter on the nested template with `valueFrom.parameter` pointing to the output of a child in that template.
For example, use this on a nested DAG whose `build` task produces a named `value`:

```yaml
outputs:
  parameters:
    - name: build-value
      valueFrom:
        parameter: "{{tasks.build.outputs.parameters.value}}"
```

For a nested Steps template, use `steps.build` instead of `tasks.build`.
If a parent DAG calls the nested template as `build-graph`, its downstream task can use `{{tasks.build-graph.outputs.parameters.build-value}}` as an argument once `build-graph` is an ancestor.
A parent Steps template uses `{{steps.build-graph.outputs.parameters.build-value}}` from a later group.
This forwards named parameter text only, not stdout or artifacts.
The source must not be a fan-out task, and a missing source value fails the graph call rather than substituting an empty string.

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
The runner rejects task directory names that would collide on a case-insensitive filesystem.
A Script task directory holds `script.py`, and a Docker task sees its directory as `/workspace`.
Relative paths written by either kind of task stay in that task directory.
For a runner-constructor script, the directory also holds `inputs.json`, the input parameters that the task received.

## Pass files between tasks

Supported Script and Container templates can declare file or directory outputs in `outputs.artifacts` and consume them through `inputs.artifacts`.
Each declaration uses `name` and `path`.
Relative paths resolve in the task directory, which is `/workspace` in a container.
The runner rejects traversal, symlinks, overlapping paths, and paths under `script.py` or `inputs.json`.

With `container_runtime="docker"`, a Container template can also declare a normalized absolute POSIX artifact path such as `/tmp/report.txt`.
Only regular files are supported at absolute paths, and the parent directory of an absolute input must already exist in the container.
The runner copies these files through Docker without mounting any additional host paths.
Absolute declarations at or below `/workspace`, `/proc`, `/sys`, and `/dev` are not accepted; use a relative declaration for a file in `/workspace`.
Absolute artifact paths in host Scripts and absolute output parameter paths in Containers or inline Scripts are not supported.

On the consuming task or step, set `arguments.artifacts` to bind each input name to a producer's output:

```yaml
arguments:
  artifacts:
    - name: report
      from: "{{tasks.build.outputs.artifacts.report}}"
```

For a DAG, the producer must be an existing dependency or ancestor in the same DAG.
For Steps, use `{{steps.build.outputs.artifacts.report}}` and put the producer in an earlier group.
The runner does not change dependency conditions, and a consumer that is otherwise eligible fails with `Error` if its producer did not succeed.
Artifact bindings on fan-out tasks or between graph scopes are not supported.

Set limits explicitly when running a workflow that uses artifacts:

```python
from hera_extensions.local_runner import ArtifactLimits, run

limits = ArtifactLimits(
    max_artifacts=8,
    max_artifact_bytes=10_000_000,
    max_total_bytes=40_000_000,
)
result = run(workflow, artifact_limits=limits, workdir="runs")
```

Add `container_runtime="docker"` if the workflow uses Container templates.

The same count, per-artifact size, and total size limits apply to relative and absolute paths.
The limits count published snapshots and input copies together, not files that task code writes itself.
When a task succeeds, the runner snapshots its declared outputs, then gives each consumer a private writable copy.
If an output is missing or cannot be copied, the producer is `Error` and publishes none of its outputs.
`OnError` and `Always` can retry a task after output collection fails, even when its command exits successfully.
Before a retry, the runner clears declared outputs in the task directory so a new attempt cannot publish stale output.
Each Docker attempt starts a new container and receives a fresh copy of its absolute-path inputs.

`result.tasks["build"].output_artifacts` lists the published outputs and their sizes in bytes.
Each record's `relative_path` is the declared path, including the leading `/` for an absolute container path.
With `workdir`, each record's `path` points to the retained host snapshot, not to the original file in the container.
Without `workdir`, handoff still works, but the workspace is deleted and `path` is `None`.
Artifact data is not included in results or written to runner logs.

## Logging

The runner logs task progress to the package-level `hera_extensions` logger at INFO level.
The library does not configure logging; call `hera_extensions.logging.configure_logging()` or configure the logger in your application.

## Errors

| Exception | Raised when |
| --- | --- |
| `UnsupportedWorkflowError` | The workflow uses an unsupported feature or is invalid. No task has run. |
| `WorkflowArgumentError` | A workflow argument is unknown or a parameter has no value. No task has run. |
| `LocalRunnerError` | A reachable Container needs Docker, but a supported local Docker daemon is unavailable. No task has run. |
| `ValueError` | `max_parallel` is less than 1, the executor or container runtime is unknown, or the workflow uses local artifacts without `artifact_limits`. |
| `TypeError` | The workflow is neither a Hera `Workflow` nor a mapping. |

`UnsupportedWorkflowError` and `WorkflowArgumentError` are subclasses of `LocalRunnerError`.
A task that fails does not raise an exception; check `result.phase`.
