# Validation

`validate()` and `run()` combine three independently identifiable finding sources:

- `local`: mandatory checks for features supported by the local runner.
- `argo`: static Argo Workflow validation groups.
- `kubernetes`: static checks for common Kubernetes `ObjectMeta` constraints.

`Issue.source` identifies the source, and `Issue.check` identifies its check group.
All configurable groups are enabled by default.

```python
from hera_local_runner import ValidationSettings, validate

settings = ValidationSettings(variables=False, kubernetes_metadata=False)
issues = validate(workflow, validation=settings)
```

`validate_argo()` runs only Argo checks.
`validate_kubernetes()` runs only Kubernetes metadata checks for `metadata.name`, `metadata.generateName`, `metadata.namespace`, labels, and annotations.
Both functions accept an Argo Workflow manifest mapping and do not contact a server or cluster.

The Kubernetes checks follow common ObjectMeta constraints, including DNS name formats and length limits, qualified label and annotation keys, label value limits, and the total annotation size limit.
They do not validate Kubernetes pod specs, CRD schemas, admission policies, or cluster state.
The Argo checks are a separate partial implementation and do not claim parity with a selected Argo release.

::: hera_local_runner.validation.ValidationSettings

::: hera_local_runner.validation.validate_argo

::: hera_local_runner.validation.validate_kubernetes
