"""The documented Argo Workflow variable tag catalog."""

from __future__ import annotations

from enum import StrEnum
from enum import nonmember

from hera_extensions.template_tags.strict_string import StrictTemplate
from hera_extensions.template_tags.strict_string import _check_unformatted


class _ParameterizedTag:
    """A tag template that must be formatted before it can be serialized as a string."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    @property
    def value(self) -> str:
        return self._value

    def __str__(self) -> str:
        _check_unformatted(self.value)
        return self.value

    def __format__(self, format_spec: str) -> str:
        return format(str(self), format_spec)

    def format(self, *args: object, **kwargs: object) -> StrictTemplate:
        return StrictTemplate(self.value.format(*args, **kwargs))


class TemplateTag(StrEnum):
    """Documented Argo variable tags, including their ``{{...}}`` delimiters.

    Format parameterized tags before rendering them, for example:
    ``TemplateTag.STEP_OUTPUT_RESULT.format(stepname="fetch")``.
    Parameterized attributes are not string enum members.
    """

    INPUT_PARAMETER = nonmember(_ParameterizedTag("{{{{inputs.parameters.{name}}}}}"))
    INPUT_PARAMETERS_JSON = "{{inputs.parameters}}"
    INPUT_ARTIFACT = nonmember(_ParameterizedTag("{{{{inputs.artifacts.{name}}}}}"))
    NODE_NAME = "{{node.name}}"

    STEP_NAME = "{{steps.name}}"
    STEP_ID = nonmember(_ParameterizedTag("{{{{steps.{stepname}.id}}}}"))
    STEP_IP = nonmember(_ParameterizedTag("{{{{steps.{stepname}.ip}}}}"))
    STEP_STATUS = nonmember(_ParameterizedTag("{{{{steps.{stepname}.status}}}}"))
    STEP_EXIT_CODE = nonmember(_ParameterizedTag("{{{{steps.{stepname}.exitCode}}}}"))
    STEP_STARTED_AT = nonmember(_ParameterizedTag("{{{{steps.{stepname}.startedAt}}}}"))
    STEP_FINISHED_AT = nonmember(_ParameterizedTag("{{{{steps.{stepname}.finishedAt}}}}"))
    STEP_HOST_NODE_NAME = nonmember(_ParameterizedTag("{{{{steps.{stepname}.hostNodeName}}}}"))
    STEP_OUTPUT_RESULT = nonmember(_ParameterizedTag("{{{{steps.{stepname}.outputs.result}}}}"))
    STEP_OUTPUT_PARAMETERS = nonmember(_ParameterizedTag("{{{{steps.{stepname}.outputs.parameters}}}}"))
    STEP_OUTPUT_PARAMETER = nonmember(_ParameterizedTag("{{{{steps.{stepname}.outputs.parameters.{name}}}}}"))
    STEP_OUTPUT_ARTIFACT = nonmember(_ParameterizedTag("{{{{steps.{stepname}.outputs.artifacts.{name}}}}}"))

    TASK_NAME = "{{tasks.name}}"
    TASK_ID = nonmember(_ParameterizedTag("{{{{tasks.{taskname}.id}}}}"))
    TASK_IP = nonmember(_ParameterizedTag("{{{{tasks.{taskname}.ip}}}}"))
    TASK_STATUS = nonmember(_ParameterizedTag("{{{{tasks.{taskname}.status}}}}"))
    TASK_EXIT_CODE = nonmember(_ParameterizedTag("{{{{tasks.{taskname}.exitCode}}}}"))
    TASK_STARTED_AT = nonmember(_ParameterizedTag("{{{{tasks.{taskname}.startedAt}}}}"))
    TASK_FINISHED_AT = nonmember(_ParameterizedTag("{{{{tasks.{taskname}.finishedAt}}}}"))
    TASK_HOST_NODE_NAME = nonmember(_ParameterizedTag("{{{{tasks.{taskname}.hostNodeName}}}}"))
    TASK_OUTPUT_RESULT = nonmember(_ParameterizedTag("{{{{tasks.{taskname}.outputs.result}}}}"))
    TASK_OUTPUT_PARAMETERS = nonmember(_ParameterizedTag("{{{{tasks.{taskname}.outputs.parameters}}}}"))
    TASK_OUTPUT_PARAMETER = nonmember(_ParameterizedTag("{{{{tasks.{taskname}.outputs.parameters.{name}}}}}"))
    TASK_OUTPUT_ARTIFACT = nonmember(_ParameterizedTag("{{{{tasks.{taskname}.outputs.artifacts.{name}}}}}"))

    REQUEST_METHOD = "{{request.method}}"
    REQUEST_URL = "{{request.url}}"
    REQUEST_BODY = "{{request.body}}"
    REQUEST_HEADERS = "{{request.headers}}"
    RESPONSE_STATUS_CODE = "{{response.statusCode}}"
    RESPONSE_BODY = "{{response.body}}"
    RESPONSE_HEADERS = "{{response.headers}}"

    CRONWORKFLOW_NAME = "{{cronworkflow.name}}"
    CRONWORKFLOW_NAMESPACE = "{{cronworkflow.namespace}}"
    CRONWORKFLOW_LABEL = nonmember(_ParameterizedTag("{{{{cronworkflow.labels.{name}}}}}"))
    CRONWORKFLOW_LABELS_JSON = "{{cronworkflow.labels.json}}"
    CRONWORKFLOW_ANNOTATION = nonmember(_ParameterizedTag("{{{{cronworkflow.annotations.{name}}}}}"))
    CRONWORKFLOW_ANNOTATIONS_JSON = "{{cronworkflow.annotations.json}}"
    CRONWORKFLOW_LAST_SCHEDULED_TIME = "{{cronworkflow.lastScheduledTime}}"
    CRONWORKFLOW_FAILED = "{{cronworkflow.failed}}"
    CRONWORKFLOW_SUCCEEDED = "{{cronworkflow.succeeded}}"

    LAST_RETRY_EXIT_CODE = "{{lastRetry.exitCode}}"
    LAST_RETRY_STATUS = "{{lastRetry.status}}"
    LAST_RETRY_DURATION = "{{lastRetry.duration}}"
    LAST_RETRY_MESSAGE = "{{lastRetry.message}}"

    POD_NAME = "{{pod.name}}"
    NODE_TASK_NAME = "{{node.taskName}}"
    RETRIES = "{{retries}}"
    LAST_RETRY = "{{lastRetry}}"
    INPUT_ARTIFACT_PATH = nonmember(_ParameterizedTag("{{{{inputs.artifacts.{name}.path}}}}"))
    OUTPUT_ARTIFACT_PATH = nonmember(_ParameterizedTag("{{{{outputs.artifacts.{name}.path}}}}"))
    OUTPUT_PARAMETER_PATH = nonmember(_ParameterizedTag("{{{{outputs.parameters.{name}.path}}}}"))

    ITEM = "{{item}}"
    ITEM_FIELD = nonmember(_ParameterizedTag("{{{{item.{fieldname}}}}}"))

    METRIC_STATUS = "{{status}}"
    METRIC_DURATION = "{{duration}}"
    METRIC_EXIT_CODE = "{{exitCode}}"
    METRIC_OUTPUT_PARAMETER = nonmember(_ParameterizedTag("{{{{outputs.parameters.{name}}}}}"))
    METRIC_OUTPUT_RESULT = "{{outputs.result}}"
    METRIC_CPU_RESOURCE_DURATION = "{{resourcesDuration.cpu}}"
    METRIC_MEMORY_RESOURCE_DURATION = "{{resourcesDuration.memory}}"

    WORKFLOW_NAME = "{{workflow.name}}"
    WORKFLOW_NAMESPACE = "{{workflow.namespace}}"
    WORKFLOW_MAIN_ENTRYPOINT = "{{workflow.mainEntrypoint}}"
    WORKFLOW_SERVICE_ACCOUNT_NAME = "{{workflow.serviceAccountName}}"
    WORKFLOW_UID = "{{workflow.uid}}"
    WORKFLOW_INPUT_PARAMETER = nonmember(_ParameterizedTag("{{{{workflow.parameters.{name}}}}}"))
    WORKFLOW_INPUT_PARAMETERS = "{{workflow.parameters}}"
    WORKFLOW_INPUT_PARAMETERS_JSON = "{{workflow.parameters.json}}"
    WORKFLOW_OUTPUT_PARAMETER = nonmember(_ParameterizedTag("{{{{workflow.outputs.parameters.{name}}}}}"))
    WORKFLOW_OUTPUT_ARTIFACT = nonmember(_ParameterizedTag("{{{{workflow.outputs.artifacts.{name}}}}}"))
    WORKFLOW_ANNOTATION = nonmember(_ParameterizedTag("{{{{workflow.annotations.{name}}}}}"))
    WORKFLOW_ANNOTATIONS_JSON = "{{workflow.annotations.json}}"
    WORKFLOW_LABEL = nonmember(_ParameterizedTag("{{{{workflow.labels.{name}}}}}"))
    WORKFLOW_LABELS_JSON = "{{workflow.labels.json}}"
    WORKFLOW_CREATION_TIMESTAMP = "{{workflow.creationTimestamp}}"
    WORKFLOW_CREATION_TIMESTAMP_FORMATTED = nonmember(
        _ParameterizedTag("{{{{workflow.creationTimestamp.{strftimechar}}}}}")
    )
    WORKFLOW_CREATION_TIMESTAMP_RFC3339 = "{{workflow.creationTimestamp.RFC3339}}"
    WORKFLOW_PRIORITY = "{{workflow.priority}}"
    WORKFLOW_DURATION = "{{workflow.duration}}"
    WORKFLOW_SCHEDULED_TIME = "{{workflow.scheduledTime}}"

    EXIT_HANDLER_WORKFLOW_STATUS = "{{workflow.status}}"
    EXIT_HANDLER_WORKFLOW_FAILURES = "{{workflow.failures}}"

    def format(self, *args: object, **kwargs: object) -> StrictTemplate:
        return StrictTemplate(str(self))


__all__ = ["TemplateTag"]
