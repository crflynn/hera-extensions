import pytest
from fixtures.workflows import dag_task_results
from fixtures.workflows import unsupported_with_items

from hera_extensions.local_runner import run
from hera_extensions.local_runner import validate
from hera_extensions.local_runner.exceptions import UnsupportedWorkflowError
from hera_extensions.validation import ValidationSettings
from hera_extensions.validation import validate as validate_statically
from hera_extensions.validation import validate_argo
from hera_extensions.validation import validate_kubernetes


def test_supported_workflow_passes_static_argo_checks():
    assert validate_argo(dag_task_results.workflow.to_dict()) == []


def test_argo_validator_reports_references_and_cycles():
    manifest = dag_task_results.workflow.to_dict()
    manifest["spec"]["templates"][0]["dag"]["tasks"].append(
        {
            "name": "bad-task",
            "template": "missing-template",
            "dependencies": ["bad-task"],
        }
    )

    issues = validate_argo(manifest)

    assert {issue.check for issue in issues} >= {"references", "control_flow"}
    assert any("cycle" in issue.message for issue in issues)
    assert any("missing-template" in issue.message for issue in issues)


def test_settings_skip_only_selected_argo_checks():
    manifest = dag_task_results.workflow.to_dict()
    script = next(template["script"] for template in manifest["spec"]["templates"] if "script" in template)
    script["source"] = "{{invalid.root}}"

    assert any(issue.check == "variables" for issue in validate_argo(manifest))
    issues = validate_argo(manifest, ValidationSettings(variables=False))

    assert not any(issue.check == "variables" for issue in issues)


def test_argo_validator_reports_an_unclosed_variable_tag():
    manifest = dag_task_results.workflow.to_dict()
    script = next(template["script"] for template in manifest["spec"]["templates"] if "script" in template)
    script["source"] = "print({{workflow.parameters.label)"

    assert [issue.message for issue in validate_argo(manifest) if issue.check == "variables"] == [
        "unclosed Argo variable delimiter"
    ]


def test_kubernetes_metadata_accepts_prefixed_and_unprefixed_keys():
    manifest = dag_task_results.workflow.to_dict()
    manifest["metadata"]["labels"] = {"team": "platform", "example.com/team": "platform"}
    manifest["metadata"]["annotations"] = {"summary": "workflow notes", "example.com/summary": "workflow notes"}

    assert validate_kubernetes(manifest) == []
    assert validate(manifest) == []


@pytest.mark.parametrize("key", ["/team", "example.com/", "example.com/team/other"])
def test_kubernetes_metadata_rejects_malformed_qualified_keys(key):
    manifest = {"metadata": {"name": "example", "labels": {key: "value"}, "annotations": {key: "value"}}}

    assert {issue.location for issue in validate_kubernetes(manifest)} == {
        f"metadata.labels[{key}]",
        f"metadata.annotations[{key}]",
    }


def test_kubernetes_metadata_checks_are_separate_from_argo_checks():
    manifest = dag_task_results.workflow.to_dict()
    manifest["metadata"]["name"] = "a" * 254
    manifest["metadata"]["generateName"] = "bad prefix-"
    manifest["metadata"]["namespace"] = "n" * 64
    manifest["metadata"]["labels"] = {"team": "x" * 64}
    manifest["metadata"]["annotations"] = {"bad key": "value"}

    issues = validate_statically(manifest)

    assert any(
        issue.source == "argo" and issue.check == "metadata" and issue.location == "metadata.name" for issue in issues
    )
    assert any(
        issue.source == "kubernetes" and issue.check == "object_metadata" and issue.location == "metadata.name"
        for issue in issues
    )
    assert any(issue.source == "kubernetes" and issue.location == "metadata.namespace" for issue in issues)
    assert any(issue.source == "kubernetes" and issue.location == "metadata.labels[team]" for issue in issues)
    assert any(issue.source == "kubernetes" and issue.location == "metadata.annotations[bad key]" for issue in issues)
    assert any(issue.source == "kubernetes" and issue.location == "metadata.generateName" for issue in issues)
    default_runner_issues = validate(manifest)
    assert any(issue.source == "kubernetes" for issue in default_runner_issues)
    assert any(issue.source == "argo" for issue in default_runner_issues)

    settings = ValidationSettings(kubernetes_metadata=False)
    assert validate_kubernetes(manifest, settings) == []
    combined_static_issues = validate_statically(manifest, settings)
    assert any(issue.source == "argo" for issue in combined_static_issues)
    assert not any(issue.source == "kubernetes" for issue in combined_static_issues)
    combined_issues = validate(manifest, validation=settings)
    assert any(issue.source == "argo" for issue in combined_issues)
    assert not any(issue.source == "kubernetes" for issue in combined_issues)


def test_local_runner_restrictions_remain_mandatory_when_configurable_checks_are_disabled():
    settings = ValidationSettings(
        manifest=False,
        metadata=False,
        workflow=False,
        references=False,
        arguments=False,
        variables=False,
        control_flow=False,
        templates=False,
        artifacts=False,
        metrics=False,
        kubernetes_metadata=False,
    )

    issues = validate(unsupported_with_items.workflow, validation=settings)

    assert any(issue.check == "local" for issue in issues)
    with pytest.raises(UnsupportedWorkflowError, match="workflow cannot run locally"):
        run(unsupported_with_items.workflow, validation=settings)
