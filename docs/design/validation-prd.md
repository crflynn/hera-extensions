# Offline Validation PRD

## Summary

The published `hera_extensions.validation` package provides standalone, offline static checks for an Argo Workflow manifest. It combines a partial set of Argo Workflow checks with common Kubernetes `ObjectMeta` checks and returns structured findings. It does not contact Argo or Kubernetes. This product contract describes that published capability; future Argo parity is a separate, undecided proposal.

## Problem and evidence

Workflow authors need actionable feedback on manifest issues without submitting a Workflow to a server or requiring a cluster. Repository evidence establishes a standalone API (`validate`, `validate_argo`, `validate_kubernetes`) and implemented checks, but does not establish user research, usage frequency, or measured outcomes. A clean result is deliberately limited: it means enabled implemented checks reported no finding, not that a server or cluster will accept or execute the Workflow.

The local runner also performs mandatory checks for its own supported execution subset. Those are a distinct capability check, exposed through `hera_extensions.local_runner.validate()` and run before execution; they are not part of the standalone validator's contract and do not establish Argo validity.

## Users and use cases

- Workflow authors inspect a manifest offline and act on findings by source, field location, and message.
- Tooling authors selectively run Argo or Kubernetes metadata groups, or configure check groups, without parsing message text for check identity.
- Local-runner users separately check whether the runner supports a Workflow before attempting local execution.

## Goals and non-goals

**Goals**
- Define the observable behavior and limits of the published standalone API.
- Keep Argo findings distinguishable from Kubernetes metadata findings.
- Avoid implying cluster acceptance or local-runner compatibility from a clean standalone result.

**Non-goals**
- Reproducing all checks of an Argo server, Kubernetes API server, CRD schema, admission chain, or controller.
- Checking pod specs, cluster state, RBAC, quotas, installed resources, or runtime execution conditions.
- Local-runner feature support checks; use the local-runner API for those.
- Claiming parity with an Argo release. Future parity is not current behavior or a commitment in this PRD.

## Success metrics

No baseline or target is established for adoption, finding quality, or coverage. The immediate acceptance measure is contract conformance: APIs return only their documented finding sources, configurable groups are respected, and documentation communicates the offline and compatibility boundaries. Product metrics and targets remain open.

## Requirements

- **REQ-01 — Standalone offline input:** Given an Argo Workflow manifest mapping, `validation.validate()` returns findings from enabled Argo and Kubernetes metadata checks without contacting an Argo server or Kubernetes cluster.
- **REQ-02 — Selective entry points:** `validate_argo()` runs Argo checks only; `validate_kubernetes()` runs common Kubernetes `ObjectMeta` checks only. Each accepts the manifest mapping and optional `ValidationSettings`.
- **REQ-03 — Findings:** Each finding identifies its `source` (`argo` or `kubernetes`), stable check-group identifier, manifest field `location`, and human-readable `message`. Consumers can classify by identifiers rather than message wording.
- **REQ-04 — Configurable groups:** All groups default enabled. `ValidationSettings` permits disabling selected Argo groups and the Kubernetes metadata group; disabling a group omits its findings and does not assert that group passed. The model is immutable and rejects extra settings.
- **REQ-05 — Implemented Argo scope:** Current Argo checks cover root manifest shape; common Workflow/template/task/parameter names; inline template references; arguments and input bindings; basic variable syntax and recognized roots; DAG dependency references/cycles; Steps group shape; template-kind exclusivity; selected image/source/retry requirements; basic artifact output constraints; and metric name/help constraints. This is a partial static implementation, not a general Argo schema or semantic validator.
- **REQ-06 — Kubernetes metadata scope:** Current Kubernetes checks cover `metadata.name`, `generateName`, `namespace`, labels, and annotations, including common DNS/qualified-name formats and lengths, label value limits, and total annotation size. They do not validate pod specs or cluster admission.
- **REQ-07 — Separate local capability checks:** The standalone validator neither claims nor performs local-runner capability checking. The local-runner `validate()`/`run()` path may add mandatory `local` findings for unsupported runner features; settings for standalone Argo/Kubernetes groups do not disable those checks.
- **REQ-08 — Honest result boundary:** A clean result must be described only as no findings from the enabled, implemented checks. It must not imply Kubernetes API acceptance, Argo server acceptance, successful controller execution, or full parity.

## User behavior

An author supplies a manifest to `validate()` and inspects each returned issue's source, location, check, and message. To isolate a source, they call `validate_argo()` or `validate_kubernetes()`. To suppress a known group for a particular invocation, they pass settings with that group disabled and interpret the result accordingly. For runner-specific compatibility they use the local-runner API separately; it can reject unsupported features regardless of configurable static checks.

## Assumptions and open decisions

- **Argo compatibility target — unresolved:** No Argo release is selected. The implementation does not claim parity with `main` or any release. Selecting and pinning a target is a prerequisite to any future parity claim.
- **Future parity — proposed, not current:** The design document inventories possible upstream-derived checks and suggests a future parity effort. It does not alter the published contract or promise implementation. Broader input kinds (WorkflowTemplate, ClusterWorkflowTemplate, CronWorkflow), strict schema validation, external reference resolution, complete variable semantics, and version-specific checks require separate decisions and scope.
- **Cluster boundary:** Even a future version-targeted offline validator cannot reproduce cluster-specific admission, live resources, installation configuration, or runtime state. Bundled structural schemas, if later adopted, would not establish live acceptance.
- **Outcome measurement:** No user research, baseline, coverage target, or quality target is present in repository evidence; these remain undecided.

## Acceptance criteria

1. Given a manifest with an implemented Argo issue, `validate_argo()` returns an Argo finding with a check identifier and field location; it returns no Kubernetes finding.
2. Given invalid common ObjectMeta and otherwise valid Argo content, `validate_kubernetes()` returns Kubernetes metadata findings only.
3. Given `ValidationSettings` disabling a group, that group's findings are omitted while enabled groups still report their findings; a disabled group is not represented as a successful check.
4. Given a manifest that has no findings in enabled implemented groups, documentation and API descriptions characterize the result as limited to those checks, not proof of server or cluster acceptance.
5. Given a Workflow unsupported by the local runner, the standalone validator's clean result (if applicable) is not treated as runner approval; the local-runner API remains the distinct capability check, unaffected by these settings.

## References

- [Validation overview](../extensions/validation/index.md)
- [Validation API](../extensions/validation/api/validation.md)
- [Offline validation design and proposed parity inventory](server-validation.md)
- [Standalone validator implementation](../../src/hera_extensions/validation/)
