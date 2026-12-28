# Helm

`HelmExpression` and `ArgoExpression` are subclasses of `str`, so they can be used directly in Hera fields that accept strings.
You can concatenate either expression with ordinary strings; Python returns a plain `str` that retains the template source.

```python
from hera.workflows import Parameter, Workflow

from hera_extensions.helm import ArgoExpression, CronWorkflowTemplate
from hera_extensions.helm import HelmExpression
from hera_extensions.schedules import DAILY

workflow = Workflow(name="manual")
workflow_source = workflow.to_yaml()

cron_template = CronWorkflowTemplate(
    name="hello",
    schedules=[DAILY],
    entrypoint="main",
    arguments=[
        Parameter(name="image", value=HelmExpression(".Values.image")),
        Parameter(name="message", value=ArgoExpression("workflow.parameters.message")),
    ],
)
combined_source = cron_template.to_yaml()
```

`HelmExpression(".Values.image")` stores `{{ .Values.image }}` as its string value.
`ArgoExpression("workflow.parameters.message")` stores:

```text
{{ `{{workflow.parameters.message}}` }}
```

Helm emits that Argo expression as the literal `{{workflow.parameters.message}}`.
Argo expressions that use backtick literals also pass through Helm without changing those literals.

Use `ArgoExpression.from_tag(tag)` when a value already includes Argo delimiters, such as `TemplateTag.WORKFLOW_NAME`.
Format parameterized tags before passing them; unformatted, empty, or multiple tags raise `ValueError`.

## Why `CronWorkflowTemplate` exists

The Argo UI lets users submit a WorkflowTemplate and set its parameters, but it does not let users set CronWorkflow parameters in the same way.
`CronWorkflowTemplate` subclasses Hera's `CronWorkflow` and builds a `WorkflowTemplate` from its workflow fields when `to_yaml()` runs.
The object's `name` sets both resource names and the generated `workflowTemplateRef.name`; use `schedules` and the workflow fields to define the schedule and template.
The YAML contains the WorkflowTemplate and its referencing CronWorkflow as separate documents.
The CronWorkflow's `workflowSpec` contains only the reference, so scheduled runs use the service account and other workflow settings from the WorkflowTemplate.

For [one local run](../../local-runner/guides/usage.md#run-a-cron-definition-once), pass the object directly to the local runner when its workflow fields do not require Helm rendering.

See the [schedule extension guide](../../schedules/) for schedule constants and cron validation.

::: hera_extensions.helm.Expression

::: hera_extensions.helm.HelmExpression

::: hera_extensions.helm.ArgoExpression

::: hera_extensions.helm.CronWorkflowTemplate
