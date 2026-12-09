# Hera Extensions

Hera Extensions adds five tools for [Hera](https://github.com/argoproj-labs/hera) workflows:

- [`hera_extensions.local_runner`](extensions/local-runner/) runs supported workflows without an Argo server or a Kubernetes cluster.
- [`hera_extensions.validation`](extensions/validation/) checks Workflow manifests offline against selected Argo and Kubernetes rules.
- [`hera_extensions.helm`](extensions/helm/) adds Helm expressions to Hera workflow definitions.
- [`hera_extensions.schedules`](extensions/schedules/) provides reusable cron values and schedule validation.
- [`hera_extensions.template_tags`](extensions/template-tags/) provides string-compatible Argo Workflow variable tags.

The runner is not a local Argo installation.
It accepts only the features listed in [Supported features](extensions/local-runner/guides/supported-features.md), and it rejects every other feature before any task runs.
A successful local run does not prove that the workflow behaves the same way in Argo.

## Status

The project is alpha.
Product requirements: [Local runner](design/local-runner.md), [Validation](design/validation.md), [Helm](design/helm.md), [Schedules](design/schedules.md), and [TemplateTag](design/template-tags.md).
The API can change between releases.

## Install

To use a local checkout from another uv project, run:

```sh
uv add --editable /path/to/hera-extensions
```

## Local runner example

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
print(result.phase, result.tasks["second"].result)  # Succeeded 7
```

## Next steps

- [Local runner](extensions/local-runner/) documents local execution, supported features, and runner APIs.
- [Validation](extensions/validation/) documents standalone Argo and Kubernetes checks.
- [Helm](extensions/helm/) documents Helm expression support and its API.
- [Schedules](extensions/schedules/) documents reusable cron values and schedule validation.
- [TemplateTag](extensions/template-tags/) provides Argo variable tag constants and their meanings.
