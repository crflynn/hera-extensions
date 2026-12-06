# Hera Local Runner

Hera Local Runner runs a documented subset of [Hera](https://github.com/argoproj-labs/hera) workflows on your machine, without an Argo server or a Kubernetes cluster.
Use it to check task logic, task order, and the values that tasks pass to each other before you submit a workflow to Argo.

The runner is not a local Argo installation.
It accepts only the features listed in [Supported features](guide/supported-features.md), and it rejects every other feature before any task runs.
A successful local run does not prove that the workflow behaves the same way in Argo.

## Status

The project is an alpha that implements the start of Phase 1 in the [PRD](design/prd.md).
It supports DAG and Steps workflows whose tasks are inline Python Script templates.
The API can change between releases.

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

## Next steps

- [Running workflows](guide/usage.md) explains arguments, results, executors, and errors.
- [Supported features](guide/supported-features.md) lists the Argo fields and variables that the runner accepts.
- [How it works](guide/how-it-works.md) describes how tasks run and how a local run differs from Argo.
- [API reference](api/index.md) lists the public classes and functions.
