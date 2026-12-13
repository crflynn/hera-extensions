import pytest
import yaml
from hera.shared import global_config
from hera.workflows import CronWorkflow
from hera.workflows import Parameter
from hera.workflows import WorkflowTemplate

from hera_extensions.helm import ArgoExpression
from hera_extensions.helm import CronWorkflowTemplate
from hera_extensions.helm import HelmExpression
from hera_extensions.schedules import CronStr
from hera_extensions.template_tags import TemplateTag


def test_helm_expression_is_padded_with_one_inner_space():
    expression = HelmExpression(" .Values.image ")

    assert str(expression) == "{{ .Values.image }}"


def test_argo_expression_is_escaped_for_helm():
    expression = ArgoExpression(" workflow.parameters.image ")

    assert str(expression) == "{{ `{{workflow.parameters.image}}` }}"


def test_argo_expression_from_tag_rejects_unformatted_template_tags():
    with pytest.raises(ValueError, match="Unformatted template string"):
        ArgoExpression.from_tag(TemplateTag.INPUT_PARAMETER)  # ty: ignore[invalid-argument-type]


@pytest.mark.parametrize("tag", ["{{}}", "{{   }}"])
def test_argo_expression_from_tag_rejects_empty_tags(tag):
    with pytest.raises(ValueError, match="non-empty expression"):
        ArgoExpression.from_tag(tag)


@pytest.mark.parametrize("tag", ["{{workflow.name}}-{{}}", "{{= {a: 1}}}"])
def test_argo_expression_from_tag_rejects_multiple_template_tags(tag):
    with pytest.raises(ValueError, match="exactly one template tag"):
        ArgoExpression.from_tag(tag)


def test_argo_expression_from_tag_accepts_open_delimiters_inside_expression():
    tag = "{{= len('{{') }}"

    assert str(ArgoExpression.from_tag(tag)) == "{{ `{{= len('{{') }}` }}"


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
    workflow_template = CronWorkflowTemplate(
        name="hello",
        schedules=[CronStr("0 * * * *")],
        entrypoint="main",
    )

    assert isinstance(workflow_template, CronWorkflow)
    rendered = workflow_template.to_yaml()
    documents = list(yaml.safe_load_all(rendered))

    assert [document["kind"] for document in documents] == ["WorkflowTemplate", "CronWorkflow"]
    assert documents[0]["metadata"]["name"] == "hello"
    assert documents[1]["metadata"]["name"] == "hello"
    assert documents[1]["spec"]["workflowSpec"] == {"workflowTemplateRef": {"name": "hello"}}
    assert documents[1]["spec"]["schedules"] == ["0 * * * *"]


def test_cron_workflow_template_keeps_service_account_on_referenced_template(monkeypatch):
    monkeypatch.setattr(global_config, "service_account_name", "global-account")
    workflow = CronWorkflowTemplate(
        name="hello",
        schedules=["0 * * * *"],
        timezone="UTC",
        service_account_name="template-account",
    )

    template, schedule = yaml.safe_load_all(workflow.to_yaml())

    assert template["spec"]["serviceAccountName"] == "template-account"
    assert schedule["spec"]["workflowSpec"] == {"workflowTemplateRef": {"name": "hello"}}
    assert schedule["spec"]["timezone"] == "UTC"


def test_cron_workflow_template_rejects_missing_name():
    workflow_template = CronWorkflowTemplate(schedules=["0 * * * *"], entrypoint="main")

    with pytest.raises(ValueError, match="name is required"):
        workflow_template.to_yaml()
