# API reference

Import these names from `hera_local_runner`.

## `run`

```python
def run(
    workflow: Workflow | Mapping[str, Any],
    arguments: Mapping[str, Any] | None = None,
    *,
    executor: Literal["subprocess", "in-process"] | Executor = "subprocess",
    max_parallel: int = 4,
    workdir: str | Path | None = None,
) -> WorkflowResult
```

Checks the workflow, runs it locally, and returns the result.
See [Running workflows](usage.md) for each argument.

Raises `UnsupportedWorkflowError`, `WorkflowArgumentError`, `ValueError`, or `TypeError` before any task runs.
A failed task does not raise an exception.

## `validate`

```python
def validate(workflow: Workflow | Mapping[str, Any]) -> list[Issue]
```

Returns the issues that prevent the workflow from running locally.
An empty list means that it can run.

## `WorkflowResult`

A frozen pydantic model.

| Field | Type | Description |
| --- | --- | --- |
| `phase` | `Phase` | `SUCCEEDED` if every task succeeded, otherwise `FAILED` |
| `entrypoint` | `str` | Name of the entrypoint template |
| `parameters` | `dict[str, str]` | Workflow parameter values used for the run |
| `tasks` | `dict[str, TaskResult]` | Result of each task or step, by name |
| `warnings` | `tuple[str, ...]` | Differences between this run and Argo |
| `run_dir` | `Path \| None` | Directory that holds the task files, or `None` when the run used a temporary directory |

Properties:

- `succeeded`: `True` when `phase` is `SUCCEEDED`.
- `failed_tasks`: the tasks whose phase is `FAILED` or `ERROR`.

## `TaskResult`

A frozen pydantic model.

| Field | Type | Description |
| --- | --- | --- |
| `name` | `str` | Task or step name |
| `template` | `str` | Name of the template that the task ran |
| `phase` | `Phase` | Phase of the task |
| `inputs` | `dict[str, str]` | Input values after substitution and defaults |
| `result` | `str \| None` | Stdout without the trailing newline; `None` unless the task succeeded |
| `stdout` | `str` | Captured stdout |
| `stderr` | `str` | Captured stderr |
| `exit_code` | `int \| None` | Exit code of the script; `None` if it did not run |
| `message` | `str \| None` | Reason for a failure, error, or omission |
| `duration_seconds` | `float \| None` | Time from the start of the task to its end |

## `Phase`

A string enum with the values `Succeeded`, `Failed`, `Error`, and `Omitted`.
See [Results](usage.md#results) for their meaning.

## `Issue`

A frozen pydantic model that describes one problem in a workflow.

| Field | Type | Description |
| --- | --- | --- |
| `location` | `str` | Path to the field in Argo field names, for example `spec.templates[main].dag.tasks[looped].withItems` |
| `message` | `str` | What is wrong |

`str(issue)` returns `"<location>: <message>"`.

## Exceptions

| Exception | Base | Description |
| --- | --- | --- |
| `LocalRunnerError` | `Exception` | Base class for errors from the runner |
| `UnsupportedWorkflowError` | `LocalRunnerError` | The workflow cannot run locally; `issues` holds a `list[Issue]` |
| `WorkflowArgumentError` | `LocalRunnerError` | A workflow argument is unknown or missing |

## Executors

### `Executor`

The protocol that `run()` uses to run one task.
It is defined in `hera_local_runner.executors`.

```python
class Executor(Protocol):
    max_parallel: int | None

    def run(self, source: str, task_dir: Path) -> ProcessOutcome: ...

    def cancel(self) -> None: ...
```

- `max_parallel` is the largest number of tasks that the executor can run at the same time, or `None` for no limit of its own.
  `run()` uses the smaller of this value and its own `max_parallel` argument.
- `run()` receives the substituted script source and the task directory, and returns a `ProcessOutcome` with `exit_code`, `stdout`, and `stderr`.
  The runner calls it from worker threads.
  If it raises an exception, the task gets the `Error` phase.
- `cancel()` is called when the run is interrupted.
  It should stop running tasks and refuse to start new ones.

### `SubprocessExecutor`

```python
SubprocessExecutor(python: str | os.PathLike[str] | None = None)
```

Runs each task in a new Python process.
`python` selects the interpreter; the default is `sys.executable`.
Pass an instance to `run(executor=...)` to use another interpreter.

### `InProcessExecutor`

```python
InProcessExecutor()
```

Runs tasks one at a time in the current interpreter.
`max_parallel` is 1, and `cancel()` does nothing.
