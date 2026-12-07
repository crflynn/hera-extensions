# Helm

`HelmExpression` and `ArgoExpression` are subclasses of `str`, so they can be used directly in Hera fields that accept strings.
You can concatenate either expression with ordinary strings; Python returns a plain `str` that retains the template source.

```python
from hera.workflows import CronWorkflow, Parameter, Workflow, WorkflowTemplate
from hera.workflows.models.io.argoproj.workflow.v1alpha1 import WorkflowTemplateRef

from hera_extensions.helm import ArgoExpression, CronWorkflowTemplate, HelmExpression

workflow = Workflow(name="manual")
workflow_source = workflow.to_yaml()

workflow_template = WorkflowTemplate(
    name="hello",
    arguments=[
        Parameter(name="image", value=HelmExpression(".Values.image")),
        Parameter(name="message", value=ArgoExpression("workflow.parameters.message")),
    ],
)
template_source = workflow_template.to_yaml()

cron_workflow = CronWorkflow(
    name="hello-schedule",
    schedules=["0 * * * *"],
    workflow_template_ref=WorkflowTemplateRef(name="hello"),
)
cron_template = CronWorkflowTemplate(
    name=workflow_template.name,
    arguments=workflow_template.arguments,
    cron_workflow=cron_workflow,
)
combined_source = cron_template.to_yaml()
```

`HelmExpression(".Values.image").to_helm()` returns `{{ .Values.image }}`.
`ArgoExpression("workflow.parameters.message").to_helm()` returns:

```text
{{ `{{workflow.parameters.message}}` }}
```

Helm emits that Argo expression as the literal `{{workflow.parameters.message}}`.

## Why `CronWorkflowTemplate` exists

The Argo UI lets users submit a WorkflowTemplate and set its parameters, but it does not let users set CronWorkflow parameters in the same way.
`CronWorkflowTemplate` subclasses Hera's `WorkflowTemplate` and adds a `CronWorkflow` that references it.
Its `to_yaml()` method emits both resources as separate YAML documents, so the UI-facing template and scheduled workflow stay together in one file.
Use the inherited WorkflowTemplate fields to define the template and `cron_workflow` to set its schedule.

::: hera_extensions.helm.Expression

::: hera_extensions.helm.HelmExpression

::: hera_extensions.helm.ArgoExpression

::: hera_extensions.helm.CronWorkflowTemplate
