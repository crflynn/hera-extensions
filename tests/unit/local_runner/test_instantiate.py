import pytest
from hera.workflows import Script
from hera.workflows import WorkflowTemplate

from hera_extensions.helm import CronWorkflowTemplate
from hera_extensions.local_runner import instantiate
from hera_extensions.local_runner import run


def workflow_spec():
    return {
        "entrypoint": "main",
        "templates": [
            {
                "name": "main",
                "script": {"image": "python:3.12", "command": ["python"], "source": "print('local')"},
            }
        ],
    }


@pytest.mark.parametrize("kind", ["WorkflowTemplate", "ClusterWorkflowTemplate"])
def test_instantiate_template_kinds(kind):
    definition = {"kind": kind, "metadata": {"name": "demo"}, "spec": workflow_spec()}

    result = instantiate(definition)

    assert result == {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {"name": "demo"},
        "spec": workflow_spec(),
    }
    assert definition["kind"] == kind


def test_instantiate_inline_cronworkflow():
    definition = {
        "kind": "CronWorkflow",
        "metadata": {"name": "scheduled-demo"},
        "spec": {"schedules": ["0 * * * *"], "workflowSpec": workflow_spec()},
    }

    result = instantiate(definition)

    assert result["kind"] == "Workflow"
    assert result["metadata"]["name"] == "scheduled-demo"
    assert result["spec"] == workflow_spec()


def test_instantiate_hera_workflow_template_object():
    template = WorkflowTemplate(
        name="demo",
        entrypoint="main",
        templates=[Script(name="main", image="python:3.12", command=["python"], source="print('local')")],
    )

    assert instantiate(template)["kind"] == "Workflow"


def test_instantiate_cronworkflowtemplate_object():
    definition = CronWorkflowTemplate(
        name="demo",
        schedules=["0 * * * *"],
        entrypoint="main",
        templates=[Script(name="main", image="python:3.12", command=["python"], source="print('local')")],
    )

    result = instantiate(definition)

    assert result["kind"] == "Workflow"
    assert result["spec"]["entrypoint"] == "main"


def test_instantiate_cronworkflow_template_reference_and_parameter_overrides():
    template = {
        "kind": "WorkflowTemplate",
        "metadata": {"name": "demo-template"},
        "spec": {
            **workflow_spec(),
            "arguments": {
                "parameters": [
                    {"name": "message", "value": "default"},
                    {"name": "other", "value": "preserved"},
                ]
            },
        },
    }
    cron = {
        "kind": "CronWorkflow",
        "metadata": {"name": "scheduled-demo"},
        "spec": {
            "workflowSpec": {
                "workflowTemplateRef": {"name": "demo-template"},
                "arguments": {"parameters": [{"name": "message", "value": "scheduled"}]},
            }
        },
    }

    result = instantiate(cron, workflow_template=template, name="one-run")

    assert result["metadata"]["name"] == "one-run"
    assert result["spec"]["arguments"]["parameters"] == [
        {"name": "message", "value": "scheduled"},
        {"name": "other", "value": "preserved"},
    ]
    assert result["spec"]["templates"] == workflow_spec()["templates"]


def test_instantiate_cluster_template_reference():
    template = {
        "kind": "ClusterWorkflowTemplate",
        "metadata": {"name": "cluster-demo"},
        "spec": workflow_spec(),
    }
    cron = {
        "kind": "CronWorkflow",
        "metadata": {"name": "scheduled-demo"},
        "spec": {"workflowSpec": {"workflowTemplateRef": {"name": "cluster-demo", "clusterScope": True}}},
    }

    assert instantiate(cron, workflow_template=template)["spec"] == workflow_spec()


def test_instantiate_converted_workflow_runs_locally():
    definition = {"kind": "WorkflowTemplate", "metadata": {"name": "demo"}, "spec": workflow_spec()}

    result = run(instantiate(definition), executor="in-process")

    assert result.phase.value == "Succeeded"


def test_cron_reference_requires_matching_local_template():
    cron = {
        "kind": "CronWorkflow",
        "metadata": {"name": "scheduled-demo"},
        "spec": {"workflowSpec": {"workflowTemplateRef": {"name": "missing"}}},
    }

    with pytest.raises(ValueError, match="locally supplied"):
        instantiate(cron)

    with pytest.raises(ValueError, match="does not match"):
        instantiate(cron, workflow_template={"kind": "WorkflowTemplate", "metadata": {"name": "other"}, "spec": {}})


def test_instantiate_rejects_unknown_kind():
    with pytest.raises(ValueError, match="expected a WorkflowTemplate"):
        instantiate({"kind": "WorkflowEventBinding"})
