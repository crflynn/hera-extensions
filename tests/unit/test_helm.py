import pytest
import yaml
from hera.workflows import CronWorkflow
from hera.workflows import Parameter
from hera.workflows import WorkflowTemplate
from hera.workflows.models.io.argoproj.workflow.v1alpha1 import WorkflowTemplateRef

from hera_local_runner.helm import ArgoExpression
from hera_local_runner.helm import CronWorkflowTemplate
from hera_local_runner.helm import HelmExpression


def test_helm_expression_is_padded_with_one_inner_space():
    expression = HelmExpression(" .Values.image ")

    assert expression.to_helm() == "{{ .Values.image }}"


def test_argo_expression_is_escaped_for_helm():
    expression = ArgoExpression(" workflow.parameters.image ")

    assert expression.to_helm() == "{{ `{{workflow.parameters.image}}` }}"


def test_helm_workflow_template_renders_escaped_argo_and_helm_expressions():
    workflow = WorkflowTemplate(
        name="images",
        arguments=[
            Parameter(name="helm-image", value=HelmExpression(".Values.image")),
            Parameter(name="argo-image", value=ArgoExpression("workflow.parameters.image")),
        ],
    )

    manifest = workflow.to_yaml()

    assert "value: '{{ .Values.image }}'" in manifest
    assert "value: '{{ `{{workflow.parameters.image}}` }}'" in manifest


def test_cron_workflow_template_renders_two_yaml_documents():
    workflow_template = WorkflowTemplate(name="hello", entrypoint="main")
    cron_workflow = CronWorkflow(
        name="hello-schedule",
        schedules=["0 * * * *"],
        workflow_template_ref=WorkflowTemplateRef(name="hello"),
    )
    workflow_template = CronWorkflowTemplate(name="hello", entrypoint="main", cron_workflow=cron_workflow)

    assert isinstance(workflow_template, WorkflowTemplate)
    rendered = workflow_template.to_yaml()
    documents = list(yaml.safe_load_all(rendered))

    assert [document["kind"] for document in documents] == ["WorkflowTemplate", "CronWorkflow"]
    assert documents[0]["metadata"]["name"] == "hello"
    assert documents[1]["spec"]["workflowSpec"]["workflowTemplateRef"]["name"] == "hello"


def test_cron_workflow_template_rejects_mismatched_reference():
    cron_workflow = CronWorkflow(
        name="hello-schedule",
        schedules=["0 * * * *"],
        workflow_template_ref=WorkflowTemplateRef(name="other"),
    )
    workflow_template = CronWorkflowTemplate(name="hello", entrypoint="main", cron_workflow=cron_workflow)

    with pytest.raises(ValueError, match="must match workflow_template.name"):
        workflow_template.to_yaml()
