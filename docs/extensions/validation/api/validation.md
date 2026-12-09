# Validation

The local runner's `validate()` and `run()` combine findings from three sources:

- `local`: mandatory checks for features supported by the local runner.
- `argo`: static Argo Workflow validation groups.
- `kubernetes`: static checks for common Kubernetes `ObjectMeta` constraints.

`Issue.source` identifies the source, and `Issue.check` identifies its check group.
All configurable groups are enabled by default.

```python
from hera_extensions.local_runner import validate
from hera_extensions.validation import ValidationSettings

settings = ValidationSettings(variables=False, kubernetes_metadata=False)
issues = validate(workflow, validation=settings)
```

`validate()` runs both static Argo checks and Kubernetes metadata checks.
It does not contact an Argo server or a Kubernetes cluster.

```python
from hera_extensions.validation import validate

manifest = workflow.to_dict()
issues = validate(manifest)
```

`validate_argo()` runs only Argo checks.
`validate_kubernetes()` runs only Kubernetes metadata checks for `metadata.name`, `metadata.generateName`, `metadata.namespace`, labels, and annotations.
Both functions accept an Argo Workflow manifest mapping and do not contact a server or cluster.

The Kubernetes checks follow common ObjectMeta constraints, including DNS name formats and length limits, qualified label and annotation keys, label value limits, and the total annotation size limit.
They do not validate Kubernetes pod specs, CRD schemas, admission policies, or cluster state.
The Argo checks are a separate partial implementation and do not claim parity with a selected Argo release.
The offline validator checks argument declarations on `templateRef` calls but cannot check their parameter bindings without the referenced template.
The Argo variable check treats `}}` as literal text when there is no opening `{{`, so compact nested JSON parameter values do not produce delimiter errors.

::: hera_extensions.validation.Issue

::: hera_extensions.validation.ValidationSettings

::: hera_extensions.validation.validate

::: hera_extensions.validation.validate_argo

::: hera_extensions.validation.validate_kubernetes
