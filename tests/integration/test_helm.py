"""Render Hera-generated chart templates with the Helm CLI."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from hera.workflows import CronWorkflow
from hera.workflows import Parameter
from hera.workflows import WorkflowTemplate
from hera.workflows.models.io.argoproj.workflow.v1alpha1 import WorkflowTemplateRef

from hera_local_runner.helm import ArgoExpression
from hera_local_runner.helm import CronWorkflowTemplate
from hera_local_runner.helm import HelmExpression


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


def test_helm_resolves_helm_expression_and_preserves_argo_expression(tmp_path):
    workflow_template = WorkflowTemplate(
        name="expression-check",
        arguments=[
            Parameter(name="helm-image", value=HelmExpression(".Values.image")),
            Parameter(name="argo-image", value=ArgoExpression("workflow.parameters.image")),
        ],
    )

    rendered = render_chart(tmp_path, workflow_template.to_yaml())

    assert len(rendered) == 1
    assert rendered[0]["kind"] == "WorkflowTemplate"
    assert parameter_values(rendered[0]) == {
        "helm-image": "example/image:1.0",
        "argo-image": "{{workflow.parameters.image}}",
    }


def test_helm_renders_cron_workflow_template_as_two_resources(tmp_path):
    cron_workflow = CronWorkflow(
        name="expression-check-schedule",
        schedules=["0 * * * *"],
        workflow_template_ref=WorkflowTemplateRef(name="expression-check"),
    )
    workflow_template = CronWorkflowTemplate(
        name="expression-check",
        arguments=[
            Parameter(name="helm-image", value=HelmExpression(".Values.image")),
            Parameter(name="argo-image", value=ArgoExpression("workflow.parameters.image")),
        ],
        cron_workflow=cron_workflow,
    )

    rendered = render_chart(tmp_path, workflow_template.to_yaml())
    resources = {document["kind"]: document for document in rendered}

    assert set(resources) == {"WorkflowTemplate", "CronWorkflow"}
    assert resources["CronWorkflow"]["spec"]["workflowSpec"]["workflowTemplateRef"]["name"] == "expression-check"
    assert parameter_values(resources["WorkflowTemplate"]) == {
        "helm-image": "example/image:1.0",
        "argo-image": "{{workflow.parameters.image}}",
    }
