import pytest
from fixtures import workflows

from hera_local_runner.exceptions import Issue
from hera_local_runner.spec import build_plan
from hera_local_runner.spec import load_spec


def plan_issues(workflow) -> list[Issue]:
    _, found = build_plan(load_spec(workflow))
    return found


def test_supported_workflows_have_no_issues():
    for workflow in (workflows.linear, workflows.diamond, workflows.steps, workflows.script_entry):
        assert plan_issues(workflow) == []


def test_dag_plan_records_dependencies():
    plan, issues = build_plan(load_spec(workflows.diamond))

    assert issues == []
    assert plan is not None
    assert plan.nodes["bottom"].dependencies == {"left", "right"}
    assert plan.fail_fast is True


def test_steps_plan_makes_each_group_depend_on_the_previous_group():
    plan, _ = build_plan(load_spec(workflows.steps))

    assert plan is not None
    assert plan.reference_prefix == "steps"
    assert plan.fail_fast is False
    assert plan.nodes["two"].dependencies == {"one"}
    assert plan.nodes["three"].dependencies == {"one"}


def test_inline_script_return_is_rejected_with_a_hint():
    issues = plan_issues(workflows.returns)

    assert len(issues) == 1
    assert "cannot return a value" in issues[0].message


def test_runner_constructor_scripts_are_rejected():
    manifest = workflows.linear.to_dict()
    manifest["spec"]["templates"][1]["script"]["args"] = ["-m", "hera.workflows.runner"]

    assert any(issue.location.endswith("script.args") for issue in plan_issues(manifest))


def test_dependency_cycles_are_rejected():
    manifest = workflows.diamond.to_dict()
    manifest["spec"]["templates"][0]["dag"]["tasks"][0]["depends"] = "bottom"

    assert any("dependency cycle" in issue.message for issue in plan_issues(manifest))


def test_unsupported_depends_operators_are_rejected():
    manifest = workflows.failing.to_dict()
    manifest["spec"]["templates"][0]["dag"]["tasks"][2]["depends"] = "broken.Failed || ok"

    assert any(issue.location.endswith("tasks[after].depends") for issue in plan_issues(manifest))


def test_references_to_tasks_that_have_not_run_are_rejected():
    manifest = workflows.diamond.to_dict()
    del manifest["spec"]["templates"][0]["dag"]["tasks"][3]["depends"]

    messages = [issue.message for issue in plan_issues(manifest)]
    assert any("has not run before this one" in message for message in messages)


def test_missing_required_task_argument_is_rejected():
    manifest = workflows.diamond.to_dict()
    del manifest["spec"]["templates"][0]["dag"]["tasks"][0]["arguments"]

    assert any("missing argument for required input 'a'" in issue.message for issue in plan_issues(manifest))


def test_other_workflow_kinds_are_rejected():
    manifest = workflows.linear.to_dict()
    manifest["kind"] = "WorkflowTemplate"

    assert [issue.location for issue in plan_issues(manifest)] == ["kind"]


def test_load_spec_copies_the_manifest():
    manifest = workflows.linear.to_dict()
    loaded = load_spec(manifest)
    loaded["spec"]["entrypoint"] = "changed"

    assert manifest["spec"]["entrypoint"] == "main"


def test_load_spec_rejects_other_types():
    with pytest.raises(TypeError):
        load_spec(42)
