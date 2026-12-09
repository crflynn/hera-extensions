# Local runner

`hera_extensions.local_runner` runs supported Hera workflows on the developer's machine without contacting Argo or Kubernetes.
It rejects unsupported workflow features before any task runs.
Python Script tasks run on the host by default; supported Container tasks [require an explicit Docker opt-in](guides/usage.md#run-container-tasks-with-docker).

## Example

```python
from hera.workflows import DAG, Workflow, script

from hera_extensions.local_runner import run


@script()
def add(a: int, b: int = 1):
    print(a + b)


with Workflow(generate_name="example-", entrypoint="main", arguments={"start": 1}) as workflow:
    with DAG(name="main"):
        first = add(name="first", arguments={"a": "{{workflow.parameters.start}}"})
        second = add(name="second", arguments={"a": first.result})
        first >> second

result = run(workflow, {"start": 5})
print(result.phase, result.tasks["second"].result)
```

## Guides

- [Running workflows](guides/usage.md) covers execution, validation, arguments, results, and logging.
- [Supported features](guides/supported-features.md) lists the workflow fields and variables accepted by the runner.
- [How it works](guides/how-it-works.md) describes the local execution model.

## API reference

- [Runner](api/runner.md) documents `run()` and runner-specific `validate()`.
- [Results](api/results.md) documents workflow and task results.
- [Executors](api/executors.md) documents built-in and custom executors.
- [Exceptions](api/exceptions.md) documents runner errors.

For static Argo and Kubernetes checks without local-runner capability checks, see the [Validation extension](../validation/).
