from typing import Any

import pytest
import yaml
from hera.workflows import ClusterWorkflowTemplate
from hera.workflows import CronWorkflow
from hera.workflows import Parameter
from hera.workflows import Script
from hera.workflows import WorkflowTemplate
from hera.workflows.models.io.argoproj.workflow.v1alpha1 import WorkflowTemplateRef

from hera_extensions.helm import CronWorkflowTemplate
from hera_extensions.local_runner import UnsupportedWorkflowError
from hera_extensions.local_runner import run
from hera_extensions.local_runner import validate

_REF = "spec.workflowSpec.workflowTemplateRef"


def _workflow_fields() -> dict[str, Any]:
    return {
        "entrypoint": "main",
        "arguments": [Parameter(name="message", value="template"), Parameter(name="other", value="kept")],
        "templates": [
            Script(
                name="main",
                image="python:3.12",
                command=["python"],
                source="print('{{workflow.parameters.message}}/{{workflow.parameters.other}}')",
            )
        ],
    }


@pytest.mark.parametrize("kind", [WorkflowTemplate, ClusterWorkflowTemplate, CronWorkflow])
@pytest.mark.parametrize("serialized", [False, True], ids=["hera", "manifest"])
def test_run_accepts_workflow_definitions_directly(kind, serialized):
    fields = _workflow_fields()
    if kind is CronWorkflow:
        fields["schedules"] = ["0 * * * *"]
    definition = kind(name="demo", **fields)
    workflow = definition.to_dict() if serialized else definition

    assert validate(workflow) == []
    assert run(workflow, executor="in-process").tasks["main"].result == "template/kept"


def test_inline_cron_ignores_schedule_conditions():
    cron = CronWorkflow(name="demo", schedules=["0 * * * *"], **_workflow_fields()).to_dict()
    cron["spec"].update(suspend=True, when="false", concurrencyPolicy="Forbid")

    assert validate(cron) == []
    result = run(cron, executor="in-process")
    assert {key: task.result for key, task in result.tasks.items()} == {"main": "template/kept"}


@pytest.mark.parametrize(
    ("cron_arguments", "run_arguments", "expected"),
    [
        ([], None, "template/kept"),
        ([Parameter(name="message", description="metadata only")], None, "template/kept"),
        ([Parameter(name="message", value="cron")], None, "cron/kept"),
        ([Parameter(name="message", value="")], None, "/kept"),
        ([Parameter(name="message", value="cron")], {"message": "call"}, "call/kept"),
    ],
)
def test_referenced_cron_parameter_precedence(cron_arguments, run_arguments, expected):
    template = WorkflowTemplate(name="demo", namespace="dev", **_workflow_fields())
    cron = CronWorkflow(
        name="scheduled",
        namespace="dev",
        schedules=["0 * * * *"],
        workflow_template_ref=WorkflowTemplateRef(name="demo"),
        arguments=cron_arguments,
    )

    assert validate(cron, workflow_template=template) == []
    result = run(cron, arguments=run_arguments, workflow_template=template, executor="in-process")
    assert result.tasks["main"].result == expected


def test_referenced_cluster_template_and_cron_entrypoint_override():
    fields = _workflow_fields()
    fields["templates"].append(
        Script(name="alternate", image="python:3.12", command=["python"], source="print('alternate')")
    )
    template = ClusterWorkflowTemplate(name="demo", **fields)
    cron = CronWorkflow(
        name="scheduled",
        schedules=["0 * * * *"],
        entrypoint="alternate",
        workflow_template_ref=WorkflowTemplateRef(name="demo", cluster_scope=True),
    )

    assert validate(cron, workflow_template=template) == []
    result = run(cron, workflow_template=template, executor="in-process")
    assert {key: task.result for key, task in result.tasks.items()} == {"alternate": "alternate"}


def test_cron_workflow_template_runs_the_workflow_from_its_rendered_pair():
    definition = CronWorkflowTemplate(
        name="demo",
        schedules=["0 * * * *"],
        workflow_template_ref=WorkflowTemplateRef(name="not-used-by-rendering"),
        **_workflow_fields(),
    )
    template, cron = yaml.safe_load_all(definition.to_yaml())

    assert validate(definition) == []
    direct = run(definition, executor="in-process")
    rendered = run(cron, workflow_template=template, executor="in-process")
    assert direct.tasks["main"].result == rendered.tasks["main"].result == "template/kept"


@pytest.mark.parametrize(
    ("template_metadata", "cluster_scope", "location", "message"),
    [
        (None, False, _REF, "pass the local WorkflowTemplate"),
        ({"name": "other"}, False, f"{_REF}.name", "does not match"),
        ({"name": "demo", "namespace": "prod"}, False, _REF, "template namespace"),
        ({"name": "demo"}, True, _REF, "expected a local ClusterWorkflowTemplate"),
        ({"name": "demo"}, "false", f"{_REF}.clusterScope", "expected a boolean"),
    ],
)
def test_cron_reference_issues_are_consistent(template_metadata, cluster_scope, location, message):
    cron = {
        "kind": "CronWorkflow",
        "metadata": {"name": "scheduled", "namespace": "dev"},
        "spec": {"workflowSpec": {"workflowTemplateRef": {"name": "demo", "clusterScope": cluster_scope}}},
    }
    template = None if template_metadata is None else {"kind": "WorkflowTemplate", "metadata": template_metadata}

    _assert_blocked(cron, location, message, workflow_template=template)


@pytest.mark.parametrize(
    ("overlay", "field", "message"),
    [
        ({"templates": []}, "templates", "cannot combine inline templates"),
        (
            {"arguments": {"parameters": [{"name": "message", "value": "a"}, {"name": "message", "value": "b"}]}},
            "arguments.parameters[1].name",
            "duplicate parameter",
        ),
    ],
)
def test_cron_reference_rejects_ambiguous_overrides(overlay, field, message):
    template = WorkflowTemplate(name="demo", **_workflow_fields())
    cron = {"kind": "CronWorkflow", "spec": {"workflowSpec": {"workflowTemplateRef": {"name": "demo"}, **overlay}}}

    _assert_blocked(cron, f"spec.workflowSpec.{field}", message, workflow_template=template)


def test_template_still_rejects_unsupported_workflow_fields():
    template = WorkflowTemplate(name="demo", service_account_name="remote", **_workflow_fields())

    _assert_blocked(template, "spec.serviceAccountName", "not supported")


def test_template_library_does_not_choose_an_entrypoint():
    fields = _workflow_fields()
    del fields["entrypoint"]
    template = WorkflowTemplate(name="library", **fields)

    _assert_blocked(template, "spec.entrypoint", "no entrypoint")


def test_unnamed_cron_workflow_template_cannot_generate_a_definition():
    definition = CronWorkflowTemplate(schedules=["0 * * * *"], **_workflow_fields())

    _assert_blocked(definition, "metadata.name", "requires a name")


def test_inline_cron_rejects_unused_local_template():
    cron = CronWorkflow(name="demo", schedules=["0 * * * *"], **_workflow_fields())
    template = WorkflowTemplate(name="demo", **_workflow_fields())

    _assert_blocked(cron, "workflow_template", "only valid for", workflow_template=template)


def _assert_blocked(workflow, location, message, *, workflow_template=None):
    issues = validate(workflow, workflow_template=workflow_template)
    assert any(issue.location == location and message in issue.message for issue in issues)
    with pytest.raises(UnsupportedWorkflowError) as raised:
        run(workflow, workflow_template=workflow_template)
    assert raised.value.issues == issues
