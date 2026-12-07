# Validation

`hera_extensions.validation` runs static checks on an Argo Workflow manifest without contacting an Argo server or a Kubernetes cluster.
Use `validate()` to run all Argo and Kubernetes metadata checks, or use `validate_argo()` or `validate_kubernetes()` to run one source of checks.

```python
from hera_extensions.validation import validate

manifest = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Workflow",
    "metadata": {"name": "example"},
    "spec": {
        "entrypoint": "main",
        "templates": [
            {
                "name": "main",
                "container": {
                    "image": "alpine:3.20",
                    "command": ["echo"],
                    "args": ["hello"],
                },
            }
        ],
    },
}

for issue in validate(manifest):
    print(issue.source, issue.location, issue.message)
```

The standalone validator does not check whether the local runner supports every workflow feature.
Use `hera_extensions.local_runner.validate()` when you need those execution-capability checks as well.

`ValidationSettings` lets you disable selected Argo check groups or the Kubernetes metadata group.
It does not prove that a cluster will accept the Workflow; server schemas, admission policies, and cluster state are outside the offline checks.

## API reference

See the [validation API](api/validation.md) for the check groups, settings, findings, and limitations.
