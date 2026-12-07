"""The documented Argo Workflow variable tag catalog."""

from __future__ import annotations

from enum import StrEnum
from string import Formatter

from hera_extensions.template_tags.strict_string import StrictTemplate
from hera_extensions.template_tags.strict_string import _check_unformatted


class TemplateTag(StrEnum):
    """Documented Argo variable tags, including their ``{{...}}`` delimiters.

    Format parameterized tags before rendering them, for example:
    ``TemplateTag.STEP_OUTPUT_RESULT.format(stepname="fetch")``.
    """

    INPUT_PARAMETER = "{{{{inputs.parameters.{name}}}}}"
    INPUT_PARAMETERS_JSON = "{{inputs.parameters}}"
    INPUT_ARTIFACT = "{{{{inputs.artifacts.{name}}}}}"
    NODE_NAME = "{{node.name}}"

    STEP_NAME = "{{steps.name}}"
    STEP_ID = "{{{{steps.{stepname}.id}}}}"
    STEP_IP = "{{{{steps.{stepname}.ip}}}}"
    STEP_STATUS = "{{{{steps.{stepname}.status}}}}"
    STEP_EXIT_CODE = "{{{{steps.{stepname}.exitCode}}}}"
    STEP_STARTED_AT = "{{{{steps.{stepname}.startedAt}}}}"
    STEP_FINISHED_AT = "{{{{steps.{stepname}.finishedAt}}}}"
    STEP_HOST_NODE_NAME = "{{{{steps.{stepname}.hostNodeName}}}}"
    STEP_OUTPUT_RESULT = "{{{{steps.{stepname}.outputs.result}}}}"
    STEP_OUTPUT_PARAMETERS = "{{{{steps.{stepname}.outputs.parameters}}}}"
    STEP_OUTPUT_PARAMETER = "{{{{steps.{stepname}.outputs.parameters.{name}}}}}"
    STEP_OUTPUT_ARTIFACT = "{{{{steps.{stepname}.outputs.artifacts.{name}}}}}"

    TASK_NAME = "{{tasks.name}}"
    TASK_ID = "{{{{tasks.{taskname}.id}}}}"
    TASK_IP = "{{{{tasks.{taskname}.ip}}}}"
    TASK_STATUS = "{{{{tasks.{taskname}.status}}}}"
    TASK_EXIT_CODE = "{{{{tasks.{taskname}.exitCode}}}}"
    TASK_STARTED_AT = "{{{{tasks.{taskname}.startedAt}}}}"
    TASK_FINISHED_AT = "{{{{tasks.{taskname}.finishedAt}}}}"
    TASK_HOST_NODE_NAME = "{{{{tasks.{taskname}.hostNodeName}}}}"
    TASK_OUTPUT_RESULT = "{{{{tasks.{taskname}.outputs.result}}}}"
    TASK_OUTPUT_PARAMETERS = "{{{{tasks.{taskname}.outputs.parameters}}}}"
    TASK_OUTPUT_PARAMETER = "{{{{tasks.{taskname}.outputs.parameters.{name}}}}}"
    TASK_OUTPUT_ARTIFACT = "{{{{tasks.{taskname}.outputs.artifacts.{name}}}}}"

    REQUEST_METHOD = "{{request.method}}"
    REQUEST_URL = "{{request.url}}"
    REQUEST_BODY = "{{request.body}}"
    REQUEST_HEADERS = "{{request.headers}}"
    RESPONSE_STATUS_CODE = "{{response.statusCode}}"
    RESPONSE_BODY = "{{response.body}}"
    RESPONSE_HEADERS = "{{response.headers}}"

    CRONWORKFLOW_NAME = "{{cronworkflow.name}}"
    CRONWORKFLOW_NAMESPACE = "{{cronworkflow.namespace}}"
    CRONWORKFLOW_LABEL = "{{{{cronworkflow.labels.{name}}}}}"
    CRONWORKFLOW_LABELS_JSON = "{{cronworkflow.labels.json}}"
    CRONWORKFLOW_ANNOTATION = "{{{{cronworkflow.annotations.{name}}}}}"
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
    INPUT_ARTIFACT_PATH = "{{{{inputs.artifacts.{name}.path}}}}"
    OUTPUT_ARTIFACT_PATH = "{{{{outputs.artifacts.{name}.path}}}}"
    OUTPUT_PARAMETER_PATH = "{{{{outputs.parameters.{name}.path}}}}"

    ITEM = "{{item}}"
    ITEM_FIELD = "{{{{item.{fieldname}}}}}"

    METRIC_STATUS = "{{status}}"
    METRIC_DURATION = "{{duration}}"
    METRIC_EXIT_CODE = "{{exitCode}}"
    METRIC_OUTPUT_PARAMETER = "{{{{outputs.parameters.{name}}}}}"
    METRIC_OUTPUT_RESULT = "{{outputs.result}}"
    METRIC_CPU_RESOURCE_DURATION = "{{resourcesDuration.cpu}}"
    METRIC_MEMORY_RESOURCE_DURATION = "{{resourcesDuration.memory}}"

    WORKFLOW_NAME = "{{workflow.name}}"
    WORKFLOW_NAMESPACE = "{{workflow.namespace}}"
    WORKFLOW_MAIN_ENTRYPOINT = "{{workflow.mainEntrypoint}}"
    WORKFLOW_SERVICE_ACCOUNT_NAME = "{{workflow.serviceAccountName}}"
    WORKFLOW_UID = "{{workflow.uid}}"
    WORKFLOW_INPUT_PARAMETER = "{{{{workflow.parameters.{name}}}}}"
    WORKFLOW_INPUT_PARAMETERS = "{{workflow.parameters}}"
    WORKFLOW_INPUT_PARAMETERS_JSON = "{{workflow.parameters.json}}"
    WORKFLOW_OUTPUT_PARAMETER = "{{{{workflow.outputs.parameters.{name}}}}}"
    WORKFLOW_OUTPUT_ARTIFACT = "{{{{workflow.outputs.artifacts.{name}}}}}"
    WORKFLOW_ANNOTATION = "{{{{workflow.annotations.{name}}}}}"
    WORKFLOW_ANNOTATIONS_JSON = "{{workflow.annotations.json}}"
    WORKFLOW_LABEL = "{{{{workflow.labels.{name}}}}}"
    WORKFLOW_LABELS_JSON = "{{workflow.labels.json}}"
    WORKFLOW_CREATION_TIMESTAMP = "{{workflow.creationTimestamp}}"
    WORKFLOW_CREATION_TIMESTAMP_FORMATTED = "{{{{workflow.creationTimestamp.{strftimechar}}}}}"
    WORKFLOW_CREATION_TIMESTAMP_RFC3339 = "{{workflow.creationTimestamp.RFC3339}}"
    WORKFLOW_PRIORITY = "{{workflow.priority}}"
    WORKFLOW_DURATION = "{{workflow.duration}}"
    WORKFLOW_SCHEDULED_TIME = "{{workflow.scheduledTime}}"

    EXIT_HANDLER_WORKFLOW_STATUS = "{{workflow.status}}"
    EXIT_HANDLER_WORKFLOW_FAILURES = "{{workflow.failures}}"

    def __str__(self) -> str:
        _check_unformatted(self)
        return str.__str__(self)

    def __format__(self, format_spec: str) -> str:
        _check_unformatted(self)
        return str.__format__(self, format_spec)

    def format(self, *args: object, **kwargs: object) -> StrictTemplate:
        if not any(field_name is not None for _, field_name, _, _ in Formatter().parse(self)):
            return StrictTemplate(str.__str__(self))
        return StrictTemplate(str.format(self, *args, **kwargs))


__all__ = ["TemplateTag"]
