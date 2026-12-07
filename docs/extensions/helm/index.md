# Helm

`hera_extensions.helm` provides expressions that Hera serializes as Helm chart source and `CronWorkflowTemplate` for rendering a WorkflowTemplate with its scheduled CronWorkflow.

`HelmExpression` and `ArgoExpression` are string subclasses.
You can concatenate them with ordinary strings and pass the resulting string to Hera fields that accept strings.

```python
from hera.workflows import Parameter, WorkflowTemplate

from hera_extensions.helm import ArgoExpression, HelmExpression

image_expression = HelmExpression(".Values.image")
image_value = image_expression + ":" + "stable"
message_expression = ArgoExpression("workflow.parameters.message")

assert isinstance(image_expression, str)
assert isinstance(message_expression, str)
assert isinstance(image_value, str)

workflow_template = WorkflowTemplate(
    name="hello",
    arguments=[
        Parameter(name="image", value=image_value),
        Parameter(name="message", value=message_expression),
    ],
)
chart_source = workflow_template.to_yaml()
```

The [Helm API reference](api/helm.md) documents the expression and template classes.
