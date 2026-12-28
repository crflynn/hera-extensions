"""Render Hera-generated chart templates with the Helm CLI."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from hera.workflows import Parameter
from hera.workflows import WorkflowTemplate

from hera_extensions.helm import ArgoExpression
from hera_extensions.helm import CronWorkflowTemplate
from hera_extensions.helm import HelmExpression
from hera_extensions.template_tags import TemplateTag


def render_chart(tmp_path: Path, manifest: str) -> list[dict]:
    helm = shutil.which("helm")
    if helm is None:
        pytest.skip("Helm CLI is required for chart-render integration tests")

    (tmp_path / "templates").mkdir()
    (tmp_path / "Chart.yaml").write_text("apiVersion: v2\nname: expression-check\nversion: 0.1.0\n")
    (tmp_path / "values.yaml").write_text('image: "example/image:1.0"\n')
    (tmp_path / "templates" / "workflow.yaml").write_text(manifest)

    result = subprocess.run(
        [helm, "template", "expression-check", str(tmp_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return [document for document in yaml.safe_load_all(result.stdout) if document is not None]


def parameter_values(manifest: dict) -> dict[str, str]:
    return {parameter["name"]: parameter["value"] for parameter in manifest["spec"]["arguments"]["parameters"]}


@pytest.mark.parametrize(
    "argo_literal",
    [
        r"""=sprig.trim(`a "quoted" 'literal' \ path`)""",
        "=sprig.trim(`first line\nsecond line`)",
        "=sprig.trim(``) + `{{literal}}`",
    ],
)
def test_helm_resolves_helm_expression_and_preserves_argo_expression(tmp_path, argo_literal):
    workflow_template = WorkflowTemplate(
        name="expression-check",
        arguments=[
            Parameter(name="helm-image", value=HelmExpression(".Values.image")),
            Parameter(name="argo-image", value=ArgoExpression("workflow.parameters.image")),
            Parameter(name="argo-literal", value=ArgoExpression(argo_literal)),
        ],
    )

    rendered = render_chart(tmp_path, workflow_template.to_yaml())

    assert len(rendered) == 1
    assert rendered[0]["kind"] == "WorkflowTemplate"
    assert parameter_values(rendered[0]) == {
        "helm-image": "example/image:1.0",
        "argo-image": "{{workflow.parameters.image}}",
        "argo-literal": "{{" + argo_literal + "}}",
    }


def test_helm_renders_fixed_and_formatted_template_tags(tmp_path):
    workflow_template = WorkflowTemplate(
        name="expression-check",
        arguments=[
            Parameter(
                name="fixed-tag",
                value=ArgoExpression.from_tag(TemplateTag.WORKFLOW_NAME),
            ),
            Parameter(
                name="formatted-tag",
                value=ArgoExpression.from_tag(TemplateTag.WORKFLOW_INPUT_PARAMETER.format(name="customer")),
            ),
            Parameter(
                name="map-tag",
                value=ArgoExpression.from_tag("{{= {a: 1} }}"),
            ),
        ],
    )

    rendered = render_chart(tmp_path, workflow_template.to_yaml())

    assert parameter_values(rendered[0]) == {
        "fixed-tag": "{{workflow.name}}",
        "formatted-tag": "{{workflow.parameters.customer}}",
        "map-tag": "{{= {a: 1} }}",
    }


def test_helm_renders_cron_workflow_template_as_two_resources(tmp_path):
    workflow_template = CronWorkflowTemplate(
        name="expression-check",
        schedules=["0 * * * *"],
        arguments=[
            Parameter(name="helm-image", value=HelmExpression(".Values.image")),
            Parameter(name="argo-image", value=ArgoExpression("workflow.parameters.image")),
        ],
    )

    rendered = render_chart(tmp_path, workflow_template.to_yaml())
    resources = {document["kind"]: document for document in rendered}

    assert set(resources) == {"WorkflowTemplate", "CronWorkflow"}
    assert resources["WorkflowTemplate"]["metadata"]["name"] == "expression-check"
    assert resources["CronWorkflow"]["metadata"]["name"] == "expression-check"
    assert resources["CronWorkflow"]["spec"]["workflowSpec"] == {"workflowTemplateRef": {"name": "expression-check"}}
    assert parameter_values(resources["WorkflowTemplate"]) == {
        "helm-image": "example/image:1.0",
        "argo-image": "{{workflow.parameters.image}}",
    }
