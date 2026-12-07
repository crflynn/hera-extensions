# Offline Argo and Kubernetes validation design

## Status and purpose

This document describes the offline Argo validator and its separate, common Kubernetes ObjectMeta checks.
An initial static validator is implemented in `src/hera_extensions/validation/`.
The implementation is intentionally partial; it does not claim parity with an Argo release or cluster admission.
The repository PRD remains a discovery draft, and the project has not selected a supported Argo version.
The design and inventory remain the reference for expanding the validator.

## Problem and current behavior

Argo's [`argo lint`](https://argo-workflows.readthedocs.io/en/latest/cli/argo_lint/) command defaults to strict validation and supports online and `--offline` modes.
The current CLI lint implementation parses manifests and sends `Workflow`, `WorkflowTemplate`, `ClusterWorkflowTemplate`, and `CronWorkflow` objects to corresponding lint service endpoints; offline mode resolves resource references from the supplied files instead of a live cluster ([CLI implementation](https://github.com/argoproj/argo-workflows/blob/main/cmd/argo/lint/lint.go)).

On the server, workflow creation calls Argo's `validate.Workflow` before persisting the object, and server dry-run still passes through that validator ([server implementation](https://github.com/argoproj/argo-workflows/blob/main/server/workflow/workflow_server.go)).
The CLI's client-side `--dry-run` is different: the CLI reference says it modifies the workflow on the client, while `--server-dry-run` sends a dry-run request to the server.

The local runner exposes `validate(workflow)` and calls `build_plan()` to check the runner's accepted feature subset ([runner](../../src/hera_extensions/local_runner/runner.py), [spec checker](../../src/hera_extensions/local_runner/spec.py)).
`run()` repeats that check before starting tasks, and does not contact Argo or Kubernetes.
Those local capability checks are not a replacement for Argo's server validation.

## Current implementation boundary

The validator package separates Argo rules in `workflow.py` and `features.py` from common Kubernetes ObjectMeta rules in `kubernetes.py`.
`validate_argo()` runs only Argo checks; `validate_kubernetes()` runs only Kubernetes metadata checks.
`validate()` and `run()` combine both sources with the local runner's mandatory feature-subset checks.

The Argo checks cover root manifest shape, common Workflow/template/task/parameter names, inline template references, arguments and input bindings, basic variable syntax/root names, DAG dependency references and cycles, Steps group shape, template-kind exclusivity, selected image/source/retry requirements, basic artifact output constraints, and metric name/help checks.
The Kubernetes checks cover ObjectMeta name and generated-name prefix formats and length limits, namespace format and length, label and annotation keys, label values, and total annotation size.
The Argo implementation does not bundle the Argo CRD schema, resolve external templates, validate CronWorkflow objects, reproduce full variable scoping or expression grammar, or reproduce every version-specific Argo semantic check.
The Kubernetes implementation does not validate pod specs, CRD schemas, admission policies, or cluster state.
These gaps are not represented as successful checks; a clean result only means the enabled implemented groups found no issue.

`Issue.source` identifies `local`, `argo`, or `kubernetes`; `Issue.check` identifies the check group within that source.
Disabling a `ValidationSettings` group does not disable local runner capability checks, so `run()` still rejects unsupported workflow features before task execution.

## Scope and compatibility boundary

The validator will implement static checks that Argo's `workflow/validate` package can perform from a manifest plus its referenced workflow definitions and defaults.
It will accept the same `Workflow` object or manifest mapping as the current `validate()` API.

Argo's upstream validator also supports WorkflowTemplates, ClusterWorkflowTemplates, and CronWorkflows.
The initial Local Runner API is Workflow-focused; broadening its input kinds is a separate API decision, but the rule inventory below includes kind-specific checks so the scope is visible.

A local implementation cannot reproduce checks that depend on the target cluster or installation.
A passing result will mean only that the selected local checks passed for the chosen schema/Argo compatibility target.
It will not prove that the Kubernetes API will accept the object or that the controller can execute it.

## Validation inventory

The inventory follows the current upstream [`workflow/validate/validate.go`](https://github.com/argoproj/argo-workflows/blob/main/workflow/validate/validate.go) rule families.
Argo changes these rules by release; implementation must select and pin a target Argo/CRD version before claiming parity.

| Validation family | Server-side checks to reproduce offline |
| --- | --- |
| Manifest decoding and schema | Parse YAML/JSON into supported Argo resource kinds; check required structure, field types, enum values, mutually exclusive fields, and unknown fields under strict parsing; validate against the selected Argo CRD schema where possible. |
| Object metadata and names | Validate object names and length limits, including the shorter CronWorkflow name limit; require, validate, and de-duplicate workflow field names such as templates, parameters, artifacts, tasks, and steps. |
| Workflow structure and defaults | Require a resolvable entrypoint where required; enforce WorkflowTemplate-reference field constraints; merge and validate workflow arguments, template defaults, workflow defaults, and referenced template specs according to Argo's validation context. |
| Resource references | Resolve inline templates, namespaced WorkflowTemplates, and ClusterWorkflowTemplates; report missing resources/templates and invalid or incomplete references. Offline resolution requires all referenced definitions to be supplied, as with `argo lint --offline`. |
| Arguments and values | Check parameter/artifact names, required values or `valueFrom`, permitted `valueFrom` forms, enum membership, artifact source/location requirements, and compatibility between supplied arguments and template inputs. Distinguish lint/template validation from submission validation, where Argo allows some values to be supplied later. |
| Variable and output resolution | Check Argo variable syntax and whether workflow, template, task, step, item, and output references are valid in their scope; verify parameter/artifact outputs and global names; validate path and type restrictions for outputs. Preserve runtime-only variables that Argo intentionally resolves later. |
| DAG and Steps control flow | Validate non-empty DAGs, unique/valid task and step names, dependency/`depends` syntax and references, incompatible dependency modes, result references, target tasks, item expansion fields, and dependency cycles; verify that task output references have the required ancestry. Validate step-group ordering and referenced templates. |
| Template kinds and fields | Require exactly one template kind; check kind-specific fields and required values; validate init-container names, retry policies, timeout forms, and fields limited to leaf or orchestration templates. For example, validate container/script image fallback through template defaults and ContainerSet structure. |
| Container, pod, and resource constraints | Check supported pod-resource keys, unsupported pod-resource claims, resource-claim/template-kind compatibility, reserved Argo sidecar names, duplicate volume/artifact mount paths, and other checks implemented by the selected Argo validator. This does not include Kubernetes admission policy evaluation. |
| Artifacts and resource templates | Validate artifact paths/locations where Argo has a static validator; validate resource-template actions, manifest YAML, and references from `manifestFrom`; check output extraction requirements for each applicable template kind. External repository connectivity and credential validity are not statically knowable. |
| Workflow-level configuration | Validate fields checked by Argo's workflow validator, including PodGC strategy and selector, pod resources, executor plugins, hooks/expressions, and other applicable workflow-spec constraints. Apply the precise rules of the pinned Argo release rather than a hand-maintained approximation. |
| Metrics | Validate Prometheus metric names, labels, help text, and values where the upstream validator checks them. |
| CronWorkflow-specific rules | Validate name length, at least one schedule, cron expressions, timezone, concurrency policy, non-negative starting deadline, and the converted Workflow spec. |
| Argo lint mode | Match strictness and lint-specific allowances that affect missing values or template entrypoints; expose the chosen mode in configuration rather than silently assuming submission semantics. |

The table describes validation families, not every version-specific field predicate.
The pinned upstream source and its tests are the rule-level implementation reference.

## Checks outside offline parity

The Argo server's semantic validator is only one part of acceptance.
The Kubernetes API server also validates the installed CRD schema and admission chain; admission webhooks and policy engines can add cluster-specific restrictions.
The offline `kubernetes_metadata` group checks common `ObjectMeta` constraints only; it does not imply that the Kubernetes API server will accept the Workflow.
RBAC, quotas, namespace defaults, installed WorkflowTemplates, controller configuration, image availability, artifact repository access, credentials, plugin availability, and runtime pod scheduling depend on cluster state or installation configuration.

The offline validator must report this boundary and must not emulate unavailable checks with guessed defaults.
Where a published Argo CRD schema can be bundled for the selected release, it can validate structural schema constraints offline; it cannot reproduce live admission policy or defaulting.

## API and settings design

Add a public, immutable `ValidationSettings` model and accept it as an optional keyword argument to `validate()` and `run()`.
The default instance enables every implemented Argo validation family and the separate Kubernetes metadata group.
No network connection or `argo` executable is used by this API.

Proposed settings groups:

| Setting | Default | Controls |
| --- | --- | --- |
| `metadata` | `True` | Argo Workflow-specific name limit and workflow-field names, formats, and uniqueness. |
| `workflow` | `True` | Entrypoint, workflow spec, defaults, hooks, PodGC, plugins, pod resources, and workflow-level configuration. |
| `references` | `True` | Local template/resource resolution and cross-resource references available in the provided input. |
| `arguments` | `True` | Parameter/artifact arguments, required values, enums, and template-input compatibility. |
| `variables` | `True` | Variable syntax, scope, references, and output resolution. |
| `control_flow` | `True` | DAG, Steps, dependency, target, loop, and result-reference checks. |
| `templates` | `True` | Template-kind exclusivity and per-kind fields, container/pod/resource checks, and artifact rules. |
| `metrics` | `True` | Metric name, label, help, and value checks. |
| `cron` | `True` | CronWorkflow-specific validation when that kind is supported by the public API. |
| `lint_mode` | `True` | Allow validation cases that Argo lint permits but submission validation rejects, such as values intentionally supplied later. |
| `kubernetes_metadata` | `True` | Kubernetes ObjectMeta name, namespace, label, and annotation constraints; this is not an Argo validation group. |

The final option names may change during implementation, but each setting must map to a documented group and be independently testable.
Disabling an Argo-compatible check must not disable the runner's mandatory local capability checks.
`Issue.source` distinguishes local runner checks from Argo checks and Kubernetes ObjectMeta checks.
`run()` must continue to reject unsupported fields and execution semantics before running any task, regardless of settings.

The explicit per-call object avoids hidden mutable global behavior and permits different validation policies in one process.
Users can share a configured instance:

```python
from hera_extensions.local_runner import validate
from hera_extensions.validation import ValidationSettings

validation = ValidationSettings(variables=False, metrics=False)
issues = validate(workflow, validation=validation)
```

A disabled group is skipped; it does not mean “passed,” and the API documentation must state which checks were disabled.
The result should expose findings with field-path locations using the existing `Issue` model, and include a stable check/group identifier so callers can distinguish validation classes without parsing message text.

## Implementation plan

1. Select the Argo release and CRD version whose validation behavior this package will target; record a compatibility policy and pin the upstream source/test references.
1. Create a fixture corpus of valid and invalid Workflow manifests for each validation family, based on Argo's own validator tests and the Hera versions in the project's supported matrix.
1. Define `ValidationSettings` as a frozen public model with all groups enabled by default; document that settings affect Argo-compatible checks only, never local runner-safety or supported-feature checks.
1. Add a validator module that consumes normalized Argo manifests and reports all actionable findings with a stable group/check id and field path; keep it independent of execution and network clients.
1. Implement structural schema validation from a versioned, bundled CRD schema if the selected schema supports the required fields; do not fetch schemas or contact a cluster at runtime.
1. Implement semantic passes for metadata/workflow structure, references, arguments and variables, DAG/Steps, template-specific constraints, workflow configuration, metrics, and CronWorkflow rules as applicable.
1. Integrate the validator into `validate()` and `run()` before task execution; preserve the current unsupported-feature findings and guarantee that validation never executes task code.
1. Add parity tests for each check group and settings toggle, plus tests proving that disabled Argo checks do not disable mandatory local capability checks.
1. Document the public settings API, pinned compatibility target, offline reference inputs, unreplicated cluster checks, and the meaning of a successful validation.

## Verification plan

- Unit-test each upstream-derived positive/negative fixture against its expected group and field location.
- For every settings group, prove the group reports a finding when enabled and omits only that group when disabled; prove other groups still report their findings.
- Verify `run()` raises before any executor call for unsupported constructs even when all configurable Argo checks are disabled.
- Validate offline WorkflowTemplate references when the definitions are included and report unresolved references when they are absent.
- Where available in CI, compare representative fixtures against the pinned Argo `argo lint --offline --strict` behavior; this is a differential test, not a runtime dependency.
- Run the project unit tests and strict documentation build after implementation; no Argo server is required for the offline checks.

## Decisions and risks

- **Argo version:** Open. Current upstream `main` is a research reference, not a compatibility promise; the project must choose a version before implementation.
- **Schema size and licensing:** Open. Determine whether and how the matching CRD schema can be bundled, versioned, and updated.
- **Validation scope:** Proposed initial API accepts the currently supported Workflow input form. Decide separately whether the public validator should accept WorkflowTemplate, ClusterWorkflowTemplate, and CronWorkflow objects.
- **Settings granularity:** The groups above are a proposal. More switches increase compatibility burden; fewer switches may not meet users' need to tailor checks.
- **False confidence:** Local checks cannot model cluster admission, live resources, RBAC, or runtime environment. Keep this caveat in API docs and findings summary.
- **Parity drift:** Argo behavior changes. Keep versioned fixtures and require an explicit compatibility review when updating the target Argo version.

## References

- [Argo `argo lint` command](https://argo-workflows.readthedocs.io/en/latest/cli/argo_lint/)
- [Argo `argo submit` command and dry-run modes](https://argo-workflows.readthedocs.io/en/latest/cli/argo_submit/)
- [Argo lint command implementation](https://github.com/argoproj/argo-workflows/blob/main/cmd/argo/commands/lint.go)
- [Argo lint implementation and lint service calls](https://github.com/argoproj/argo-workflows/blob/main/cmd/argo/lint/lint.go)
- [Argo server workflow creation and semantic validation](https://github.com/argoproj/argo-workflows/blob/main/server/workflow/workflow_server.go)
- [Argo workflow validation implementation](https://github.com/argoproj/argo-workflows/blob/main/workflow/validate/validate.go)
- [Local Runner `validate()` and `run()`](../../src/hera_extensions/local_runner/runner.py)
- [Kubernetes object name constraints](https://kubernetes.io/docs/concepts/overview/working-with-objects/names/)
- [Kubernetes label key and value constraints](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/)
- [Local Runner supported-feature checker](../../src/hera_extensions/local_runner/spec.py)
