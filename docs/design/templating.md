# Templating extension plan

This page records the design and implementation of the Helm-compatible Argo templating extension.
The public API is in the [`hera_extensions.helm` reference](../extensions/helm/api/helm.md).

## Problem

Hera emits Argo expressions such as `{{workflow.parameters.name}}` in generated manifests.
Helm also uses `{{ ... }}` as its template delimiter, so Helm can interpret an Argo expression before Argo receives the manifest.
The extension must preserve Argo expressions while allowing Helm values in the same manifest.

The Argo UI lets users submit a WorkflowTemplate and set its parameters, but it does not let users set CronWorkflow parameters in the same way.
The extension therefore emits a WorkflowTemplate for UI submissions and a CronWorkflow that references it for scheduled runs.

## Goals

- Represent Helm and Argo expressions as distinct Python values.
- Render Helm expressions with exactly one space after `{{` and before `}}`.
- Escape Argo expressions in the Helm chart source so Helm treats their delimiters as literal output, not as Helm actions.
- After Helm renders the chart, preserve Argo expressions without whitespace inside their delimiters.
- Generate Helm-safe manifests without changing the user's Argo expression text in the rendered manifest.
- Provide a `CronWorkflowTemplate` composition that emits both a WorkflowTemplate and a CronWorkflow as separate YAML documents.
- Reuse Hera's existing models and serialization where possible.

## Non-goals

- Implement Helm rendering, chart packaging, or a Helm dependency.
- Change Hera's built-in template rendering or the local runner's execution semantics.
- Introduce a Kubernetes custom resource named `CronWorkflowTemplate`; this is a Python-side composition only.
- Make the Argo UI parameterize CronWorkflow schedules directly.

## Proposed API and rendering

Define an `Expression` base type and child types named `HelmExpression` and `ArgoExpression`.
`HelmExpression.to_helm()` adds the required whitespace around its Helm expression.
`ArgoExpression.to_helm()` must emit Helm template syntax that outputs the Argo expression as literal text, so Helm does not evaluate the Argo expression as a Helm action.
For example, Helm source can use `{{ `{{workflow.parameters.image}}` }}` to produce the literal Argo expression `{{workflow.parameters.image}}`.
The Helm delimiters in that escape syntax have exactly one space on the inside, while the resulting Argo delimiters have no inner whitespace.

The resulting manifest text must distinguish a Helm expression such as `{{ .Values.image }}` from an Argo expression such as `{{workflow.parameters.image}}`.
The renderer must not normalize whitespace within either expression body.

Use child classes at the boundary where values enter Hera's manifest fields, rather than rewriting a completed YAML string with regular expressions.
That keeps the expression's dialect explicit until serialization and avoids treating arbitrary braces in scripts or strings as templates.

`HelmExpression` and `ArgoExpression` are string subclasses whose rendered Helm source can be passed directly to Hera fields.
Hera's `to_yaml()` method serializes those values; `CronWorkflowTemplate` subclasses Hera's `WorkflowTemplate` and adds a `CronWorkflow` field.

## `CronWorkflowTemplate` composition

`CronWorkflowTemplate` subclasses Hera's `WorkflowTemplate` and adds a `CronWorkflow` field.
This keeps the UI-facing template definition on the same object as the schedule that references it.
Its `to_yaml()` method renders the inherited WorkflowTemplate as the first YAML document and the referenced CronWorkflow as the second.
The two Kubernetes resources must have a valid `workflowSpec.workflowTemplateRef` relationship.
The method fails clearly if the CronWorkflow does not reference this template's name.

The WorkflowTemplate is the UI-facing resource: users can submit it from the Argo UI and set its parameters there.
The CronWorkflow provides scheduled runs and references the same template.
The Python composition avoids asking users to maintain two independent workflow definitions.

## Implementation plan

1. Confirm Hera's supported WorkflowTemplate and CronWorkflow constructors, build methods, YAML serializers, and parameter models with the pinned dependency range.
1. Define the expression base class and dialect-specific child classes, including their exact string rendering contract.
1. Use the expression values directly in Hera fields and preserve Hera's YAML structure and quoting; do not perform blanket brace replacement.
1. Implement `CronWorkflowTemplate` as a Hera `WorkflowTemplate` subclass with a `CronWorkflow` field; validate the reference and emit both resources with `to_yaml()`.
1. Add examples showing Argo-only expressions, Helm-only expressions, both expression types in one manifest, and a UI-parameterizable CronWorkflowTemplate.
1. Document that generated YAML contains two resources and that CronWorkflow parameters are set through the WorkflowTemplate in the UI, not through the CronWorkflow editor.

## Acceptance criteria

- Helm expressions serialize with exactly one inner space on both sides, for example `{{ .Values.image }}`.
- Argo expressions in the generated Helm source are escaped from Helm evaluation, and the rendered manifest contains the original Argo expression with no inner padding.
- A Helm and an Argo expression can occur in the same manifest; Helm evaluates the Helm expression and emits the Argo expression unchanged for Argo to evaluate later.
- Ordinary text containing braces is not rewritten as a template expression.
- `CronWorkflowTemplate` emits exactly two YAML documents: the referenced WorkflowTemplate followed by its CronWorkflow.
- The generated CronWorkflow refers to the emitted WorkflowTemplate, and the WorkflowTemplate exposes the intended input parameters.
- Invalid or mismatched resource references produce a clear error before serialization.
- Tests parse the emitted YAML as two documents and verify the resource kinds, names, reference, parameters, and exact expression strings.

## Risks and decisions to resolve

- The package does not pin Helm; confirm escaping with the Helm versions targeted by a chart before deployment.
- Treat Helm expression bodies as opaque text; do not parse or rewrite Helm functions and pipelines.
- Keep the YAML document separator outside each Hera-generated document.
- Check Argo UI behavior and CronWorkflow-to-WorkflowTemplate references against the supported Argo version before claiming UI parameterization.
