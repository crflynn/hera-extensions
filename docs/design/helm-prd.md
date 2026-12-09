# Helm Extension PRD

## Summary

The Helm extension helps Hera users produce chart source that can contain both Helm values and Argo Workflows expressions, without Helm consuming the Argo delimiters. It also provides a single Python composition for a UI-submittable `WorkflowTemplate` and its scheduled `CronWorkflow`.

## Problem and evidence

Hera-generated manifests can contain Argo expressions such as `{{workflow.parameters.name}}`. Helm uses the same `{{ ... }}` delimiters, so it can interpret an Argo expression before Argo receives the manifest. Users need to preserve the expression for Argo while allowing Helm to evaluate Helm values in the same manifest. [Templating design](templating.md)

The Argo UI supports submitting a `WorkflowTemplate` with parameters, but does not offer the same parameter-setting flow for a `CronWorkflow`. A separately defined template and schedule can duplicate workflow fields. The extension composes the UI-facing template and scheduled workflow in one output. [API reference](../extensions/helm/api/helm.md)

Evidence here is the published API and design documentation; no user research or usage data is provided.

## Users and use cases

- Hera authors building Helm charts for Argo Workflows who need Helm values and Argo expressions in one manifest.
- Authors who want one workflow definition usable for both manual UI submissions (with parameters) and scheduled runs.

## Goals and non-goals

**Goals**
- Keep Helm and Argo expression text distinguishable and preserve each dialect for its intended renderer.
- Let authors compose both expression types with ordinary string content for use in Hera string fields.
- Generate a UI-facing `WorkflowTemplate` and a `CronWorkflow` that references it from one composition.

**Non-goals**
- Implement Helm rendering or chart packaging.
- Change Hera's built-in template rendering or local-runner behavior.
- Provide a Kubernetes `CronWorkflowTemplate` resource or make the Argo UI parameterize a `CronWorkflow` directly.

## Success metrics

No baseline, adoption data, or numeric target is available. Product outcomes to assess are: generated chart source retains Argo expressions for Argo after Helm rendering; Helm expressions remain available for Helm evaluation; and one composition yields a usable manual template plus its referencing schedule. Measurement method and targets remain open.

## Requirements

- **REQ-01 — Helm expressions:** Authors can represent a Helm expression as a string usable in Hera string fields. Its chart-source form has one space inside each delimiter (for example, `{{ .Values.image }}`).
- **REQ-02 — Argo expression preservation:** Authors can represent an Argo expression so Helm emits its original delimiter-and-body text literally, without inner delimiter whitespace, for Argo to evaluate.
- **REQ-03 — Mixed content:** Helm expressions, Argo expressions, and ordinary strings can be used together in a manifest. Each expression retains its intended rendering behavior; ordinary text containing braces is not treated as an expression by this extension.
- **REQ-04 — Manual and scheduled use:** A `CronWorkflowTemplate` produces a `WorkflowTemplate` for UI submissions and a `CronWorkflow` for scheduled runs. The schedule references that template, and the template exposes the workflow inputs.
- **REQ-05 — Consistent identity:** The composition uses its supplied name for both resources and for the schedule's template reference. If no name is supplied, serialization reports a clear error.
- **REQ-06 — Combined output:** Serialization emits the `WorkflowTemplate` followed by the referencing `CronWorkflow` as two separate YAML documents.

## User behavior

Authors construct expression values and pass them into Hera fields that accept strings; concatenating an expression with ordinary strings yields usable string content. To support both manual and scheduled execution, authors supply the workflow fields and schedule to `CronWorkflowTemplate`. Users set parameters through the WorkflowTemplate in the Argo UI; scheduled executions use the generated CronWorkflow reference.

## Assumptions and open decisions

- Helm rendering is performed by the chart consumer; the extension itself does not render charts.
- Exact Helm-version compatibility is not established by the package documentation. Confirm escaping against the Helm versions used by consumers before making a compatibility claim.
- Supported Argo versions and the UI behavior for the generated template reference are not specified. Confirm compatibility before making broader guarantees.
- No success baselines or targets, adoption measures, or product owner for future compatibility decisions are documented.

## Acceptance criteria

1. Given a Helm expression `.Values.image`, generated chart source contains `{{ .Values.image }}` for Helm to evaluate.
2. Given an Argo expression `workflow.parameters.message`, generated chart source protects it from Helm evaluation, and after Helm rendering its expression text is exactly `{{workflow.parameters.message}}`.
3. Given Helm and Argo expressions in the same manifest, both retain their respective behavior; ordinary brace-containing text is not rewritten as a template expression.
4. Given a named `CronWorkflowTemplate` with workflow inputs and a schedule, serialization yields exactly two YAML documents in order: a `WorkflowTemplate` and a `CronWorkflow`; their names match, the CronWorkflow references that template, and the template contains the supplied inputs.
5. Given the generated WorkflowTemplate in the Argo UI, a user can submit it and set its parameters; the generated CronWorkflow provides the scheduled path using the same template.
6. Given a `CronWorkflowTemplate` without a name, serialization fails with a clear error rather than emitting resources with an absent reference.

## References

- [Helm extension overview](../extensions/helm/index.md)
- [Helm API reference](../extensions/helm/api/helm.md)
- [Templating design](templating.md)
