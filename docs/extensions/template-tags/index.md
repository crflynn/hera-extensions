# TemplateTag

`hera_extensions.template_tags.TemplateTag` provides constants for the variable tags documented by Argo Workflows.
Fixed tags are strings and can be used directly in Hera fields.
Parameterized tags are format-only attributes, not string enum members.
Call `.format(...)` before using them in Hera fields or rendering them as text.
Iterating `TemplateTag` lists only fixed tags.

```python
from hera_extensions.template_tags import TemplateTag

message = TemplateTag.WORKFLOW_NAME
customer = TemplateTag.INPUT_PARAMETER.format(name="customer")
result = TemplateTag.STEP_OUTPUT_RESULT.format(stepname="fetch")
```

Calling `.format()` without a required field raises `KeyError`.
Formatted values remain strict and raise `ValueError` if format fields remain when rendered.
The caller supplies Argo identifiers and format strings; the extension does not validate them.

## Tag reference

The references below follow the [Argo Workflows variable reference](https://argo-workflows.readthedocs.io/en/latest/variables/#reference).
`<NAME>`, `<STEPNAME>`, `<TASKNAME>`, `<FIELDNAME>`, and `<STRFTIMECHAR>` map to the `.format(...)` keys `name`, `stepname`, `taskname`, `fieldname`, and `strftimechar`, respectively.

### All templates

| Attribute | Tag | Meaning |
| --- | --- | --- |
| `INPUT_PARAMETER` | `{{inputs.parameters.<NAME>}}` | An input parameter. |
| `INPUT_PARAMETERS_JSON` | `{{inputs.parameters}}` | All input parameters as a JSON string. |
| `INPUT_ARTIFACT` | `{{inputs.artifacts.<NAME>}}` | An input artifact. |
| `NODE_NAME` | `{{node.name}}` | The full node name. |

### Steps templates

| Attribute | Tag | Meaning |
| --- | --- | --- |
| `STEP_NAME` | `{{steps.name}}` | The current step name. |
| `STEP_ID` | `{{steps.<STEPNAME>.id}}` | The unique ID of a previous container step. |
| `STEP_IP` | `{{steps.<STEPNAME>.ip}}` | The IP address of a previous daemon container step. |
| `STEP_STATUS` | `{{steps.<STEPNAME>.status}}` | The phase status of a previous step. |
| `STEP_EXIT_CODE` | `{{steps.<STEPNAME>.exitCode}}` | The exit code of a previous script or container step. |
| `STEP_STARTED_AT` | `{{steps.<STEPNAME>.startedAt}}` | The start time of a previous step. |
| `STEP_FINISHED_AT` | `{{steps.<STEPNAME>.finishedAt}}` | The finish time of a previous step. |
| `STEP_HOST_NODE_NAME` | `{{steps.<STEPNAME>.hostNodeName}}` | The host node where a previous step ran. |
| `STEP_OUTPUT_RESULT` | `{{steps.<STEPNAME>.outputs.result}}` | The result of a previous container, script, or HTTP step. |
| `STEP_OUTPUT_PARAMETERS` | `{{steps.<STEPNAME>.outputs.parameters}}` | For looped steps, a JSON array of output parameter maps from each invocation. |
| `STEP_OUTPUT_PARAMETER` | `{{steps.<STEPNAME>.outputs.parameters.<NAME>}}` | A previous step's output parameter; for looped steps, an array of values. |
| `STEP_OUTPUT_ARTIFACT` | `{{steps.<STEPNAME>.outputs.artifacts.<NAME>}}` | A previous step's output artifact. |

### DAG templates

| Attribute | Tag | Meaning |
| --- | --- | --- |
| `TASK_NAME` | `{{tasks.name}}` | The current task name. |
| `TASK_ID` | `{{tasks.<TASKNAME>.id}}` | The unique ID of a previous container task. |
| `TASK_IP` | `{{tasks.<TASKNAME>.ip}}` | The IP address of a previous daemon container task. |
| `TASK_STATUS` | `{{tasks.<TASKNAME>.status}}` | The phase status of a previous task. |
| `TASK_EXIT_CODE` | `{{tasks.<TASKNAME>.exitCode}}` | The exit code of a previous script or container task. |
| `TASK_STARTED_AT` | `{{tasks.<TASKNAME>.startedAt}}` | The start time of a previous task. |
| `TASK_FINISHED_AT` | `{{tasks.<TASKNAME>.finishedAt}}` | The finish time of a previous task. |
| `TASK_HOST_NODE_NAME` | `{{tasks.<TASKNAME>.hostNodeName}}` | The host node where a previous task ran. |
| `TASK_OUTPUT_RESULT` | `{{tasks.<TASKNAME>.outputs.result}}` | The result of a previous container, script, or HTTP task. |
| `TASK_OUTPUT_PARAMETERS` | `{{tasks.<TASKNAME>.outputs.parameters}}` | For looped tasks, a JSON array of output parameter maps from each invocation. |
| `TASK_OUTPUT_PARAMETER` | `{{tasks.<TASKNAME>.outputs.parameters.<NAME>}}` | A previous task's output parameter; for looped tasks, an array of values. |
| `TASK_OUTPUT_ARTIFACT` | `{{tasks.<TASKNAME>.outputs.artifacts.<NAME>}}` | A previous task's output artifact. |

### HTTP templates

These tags are available only in an HTTP template's `successCondition`.

| Attribute | Tag | Meaning |
| --- | --- | --- |
| `REQUEST_METHOD` | `{{request.method}}` | The request method. |
| `REQUEST_URL` | `{{request.url}}` | The request URL. |
| `REQUEST_BODY` | `{{request.body}}` | The request body. |
| `REQUEST_HEADERS` | `{{request.headers}}` | The request headers. |
| `RESPONSE_STATUS_CODE` | `{{response.statusCode}}` | The response status code. |
| `RESPONSE_BODY` | `{{response.body}}` | The response body. |
| `RESPONSE_HEADERS` | `{{response.headers}}` | The response headers. |

### CronWorkflows

| Attribute | Tag | Meaning |
| --- | --- | --- |
| `CRONWORKFLOW_NAME` | `{{cronworkflow.name}}` | The CronWorkflow name. |
| `CRONWORKFLOW_NAMESPACE` | `{{cronworkflow.namespace}}` | The CronWorkflow namespace. |
| `CRONWORKFLOW_LABEL` | `{{cronworkflow.labels.<NAME>}}` | A CronWorkflow label. |
| `CRONWORKFLOW_LABELS_JSON` | `{{cronworkflow.labels.json}}` | All CronWorkflow labels as a JSON string. |
| `CRONWORKFLOW_ANNOTATION` | `{{cronworkflow.annotations.<NAME>}}` | A CronWorkflow annotation. |
| `CRONWORKFLOW_ANNOTATIONS_JSON` | `{{cronworkflow.annotations.json}}` | All CronWorkflow annotations as a JSON string. |
| `CRONWORKFLOW_LAST_SCHEDULED_TIME` | `{{cronworkflow.lastScheduledTime}}` | The last scheduled time; `nil` before the first run. |
| `CRONWORKFLOW_FAILED` | `{{cronworkflow.failed}}` | The number of failed child workflows. |
| `CRONWORKFLOW_SUCCEEDED` | `{{cronworkflow.succeeded}}` | The number of successful child workflows. |

### Retry strategy expressions

| Attribute | Tag | Meaning |
| --- | --- | --- |
| `LAST_RETRY_EXIT_CODE` | `{{lastRetry.exitCode}}` | The last retry's exit code. |
| `LAST_RETRY_STATUS` | `{{lastRetry.status}}` | The last retry's status. |
| `LAST_RETRY_DURATION` | `{{lastRetry.duration}}` | The last retry's duration in seconds. |
| `LAST_RETRY_MESSAGE` | `{{lastRetry.message}}` | The last retry's message. |

Argo documents these retry values as strings in retry expressions.

### Container and script templates

| Attribute | Tag | Meaning |
| --- | --- | --- |
| `POD_NAME` | `{{pod.name}}` | The container or script pod name. |
| `NODE_TASK_NAME` | `{{node.taskName}}` | The attempt name; available in Argo v4.2 and later. |
| `RETRIES` | `{{retries}}` | The retry number when a retry strategy is configured. |
| `LAST_RETRY` | `{{lastRetry}}` | The last retry object with `exitCode`, `status`, `duration`, and `message`. |
| `INPUT_ARTIFACT_PATH` | `{{inputs.artifacts.<NAME>.path}}` | The local path of an input artifact. |
| `OUTPUT_ARTIFACT_PATH` | `{{outputs.artifacts.<NAME>.path}}` | The local path of an output artifact. |
| `OUTPUT_PARAMETER_PATH` | `{{outputs.parameters.<NAME>.path}}` | The local path of an output parameter. |

### Loops

| Attribute | Tag | Meaning |
| --- | --- | --- |
| `ITEM` | `{{item}}` | The current item in a `withItems` or `withParam` loop. |
| `ITEM_FIELD` | `{{item.<FIELDNAME>}}` | A field of the current item when the loop item is a map. |

### Template metrics

| Attribute | Tag | Meaning |
| --- | --- | --- |
| `METRIC_STATUS` | `{{status}}` | The phase status of the template emitting the metric. |
| `METRIC_DURATION` | `{{duration}}` | The template duration in seconds. |
| `METRIC_EXIT_CODE` | `{{exitCode}}` | The template exit code. |
| `INPUT_PARAMETER` | `{{inputs.parameters.<NAME>}}` | An input parameter. |
| `METRIC_OUTPUT_PARAMETER` | `{{outputs.parameters.<NAME>}}` | An output parameter. |
| `METRIC_OUTPUT_RESULT` | `{{outputs.result}}` | The template result. |
| `METRIC_CPU_RESOURCE_DURATION` | `{{resourcesDuration.cpu}}` | CPU resource duration in seconds, when available. |
| `METRIC_MEMORY_RESOURCE_DURATION` | `{{resourcesDuration.memory}}` | Memory resource duration in seconds, when available. |
| `RETRIES` | `{{retries}}` | The retry count. |
| `POD_NAME` | `{{pod.name}}` | The pod name for a template that runs in a pod. |

For real-time metrics, Argo documents `{{workflow.duration}}` for Workflow-level metrics and `{{duration}}` for Template-level metrics.

### Global workflow variables

| Attribute | Tag | Meaning |
| --- | --- | --- |
| `WORKFLOW_NAME` | `{{workflow.name}}` | The workflow name. |
| `WORKFLOW_NAMESPACE` | `{{workflow.namespace}}` | The workflow namespace. |
| `WORKFLOW_MAIN_ENTRYPOINT` | `{{workflow.mainEntrypoint}}` | The workflow's initial entrypoint. |
| `WORKFLOW_SERVICE_ACCOUNT_NAME` | `{{workflow.serviceAccountName}}` | The workflow service account name. |
| `WORKFLOW_UID` | `{{workflow.uid}}` | The workflow UID. |
| `WORKFLOW_INPUT_PARAMETER` | `{{workflow.parameters.<NAME>}}` | A workflow input parameter. |
| `WORKFLOW_INPUT_PARAMETERS` | `{{workflow.parameters}}` | All workflow input parameters as JSON; deprecated and incompatible with expression tags. |
| `WORKFLOW_INPUT_PARAMETERS_JSON` | `{{workflow.parameters.json}}` | All workflow input parameters as JSON. |
| `WORKFLOW_OUTPUT_PARAMETER` | `{{workflow.outputs.parameters.<NAME>}}` | A global output parameter. |
| `WORKFLOW_OUTPUT_ARTIFACT` | `{{workflow.outputs.artifacts.<NAME>}}` | A global output artifact. |
| `WORKFLOW_ANNOTATION` | `{{workflow.annotations.<NAME>}}` | A workflow annotation. |
| `WORKFLOW_ANNOTATIONS_JSON` | `{{workflow.annotations.json}}` | All workflow annotations as JSON. |
| `WORKFLOW_LABEL` | `{{workflow.labels.<NAME>}}` | A workflow label. |
| `WORKFLOW_LABELS_JSON` | `{{workflow.labels.json}}` | All workflow labels as JSON. |
| `WORKFLOW_CREATION_TIMESTAMP` | `{{workflow.creationTimestamp}}` | The creation timestamp in RFC 3339 format. |
| `WORKFLOW_CREATION_TIMESTAMP_FORMATTED` | `{{workflow.creationTimestamp.<STRFTIMECHAR>}}` | The creation timestamp formatted with a `strftime` character. |
| `WORKFLOW_CREATION_TIMESTAMP_RFC3339` | `{{workflow.creationTimestamp.RFC3339}}` | The creation timestamp in RFC 3339 format. |
| `WORKFLOW_PRIORITY` | `{{workflow.priority}}` | The workflow priority. |
| `WORKFLOW_DURATION` | `{{workflow.duration}}` | Estimated workflow duration in seconds. |
| `WORKFLOW_SCHEDULED_TIME` | `{{workflow.scheduledTime}}` | The scheduled runtime in RFC 3339 format; available only for CronWorkflows. |

### Exit handlers

| Attribute | Tag | Meaning |
| --- | --- | --- |
| `EXIT_HANDLER_WORKFLOW_STATUS` | `{{workflow.status}}` | The workflow status: `Succeeded`, `Failed`, or `Error`. |
| `EXIT_HANDLER_WORKFLOW_FAILURES` | `{{workflow.failures}}` | JSON objects describing nodes that failed or errored. |

## Scope and limitations

This catalog follows the documented variable reference and includes context-specific tags.
It does not validate whether a tag is available in a particular field or Argo version.
It does not parse or evaluate expression tags, which can contain arbitrary expressions.
Simple tags may fail to interpolate when whitespace appears inside the braces; Argo recommends omitting that whitespace.

## API reference

See the [TemplateTag API](api/template-tags.md) for fixed and parameterized tags.
