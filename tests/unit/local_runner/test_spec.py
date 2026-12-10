import copy
import pkgutil
from typing import Any

import pytest
from fixtures import workflows
from fixtures.workflows import argo_continue_on
from fixtures.workflows import argo_exit_handler_dag
from fixtures.workflows import argo_expression_variable_reference
from fixtures.workflows import argo_expression_when
from fixtures.workflows import argo_pending_timeout
from fixtures.workflows import argo_retry_backoff
from fixtures.workflows import argo_task_status_when
from fixtures.workflows import argo_template_timeout
from fixtures.workflows import argo_template_timeout_duration
from fixtures.workflows import argo_workflow_status_arguments
from fixtures.workflows import argo_workflow_timeout
from fixtures.workflows import dag_dependencies_list
from fixtures.workflows import dag_fail_fast_disabled
from fixtures.workflows import dag_fan_in
from fixtures.workflows import dag_task_results
from fixtures.workflows import hera_dag_fanout_statuses
from fixtures.workflows import hera_dynamic_dag_fanout
from fixtures.workflows import hera_dynamic_dag_with_param_input
from fixtures.workflows import hera_dynamic_dag_with_sequence
from fixtures.workflows import hera_dynamic_dag_with_sequence_bounds
from fixtures.workflows import hera_dynamic_dag_with_sequence_multiple_bounds
from fixtures.workflows import hera_dynamic_dag_with_sequence_parameter
from fixtures.workflows import hera_dynamic_steps_with_param
from fixtures.workflows import hera_dynamic_steps_with_param_input
from fixtures.workflows import hera_dynamic_steps_with_sequence
from fixtures.workflows import hera_dynamic_steps_with_sequence_bounds
from fixtures.workflows import hera_dynamic_steps_with_sequence_input
from fixtures.workflows import hera_dynamic_steps_with_sequence_parameter
from fixtures.workflows import hera_exit_handler
from fixtures.workflows import hera_item_field_mapping
from fixtures.workflows import hera_retry_strategy
from fixtures.workflows import hera_static_dag_fanout
from fixtures.workflows import hera_static_dag_with_items
from fixtures.workflows import hera_static_dag_with_sequence
from fixtures.workflows import hera_static_fanout
from fixtures.workflows import hera_steps_when
from fixtures.workflows import hera_when
from fixtures.workflows import inline_script_return
from fixtures.workflows import nested_dag
from fixtures.workflows import nested_steps
from fixtures.workflows import runner_script
from fixtures.workflows import steps_parallel_groups
from fixtures.workflows import unsupported_container_template
from fixtures.workflows import unsupported_depends_operators
from fixtures.workflows import unsupported_nested_result
from fixtures.workflows import unsupported_runner_outputs
from fixtures.workflows import unsupported_template_recursion
from fixtures.workflows import unsupported_when
from fixtures.workflows import unsupported_with_items

from hera_extensions.local_runner import UnsupportedWorkflowError
from hera_extensions.local_runner import run
from hera_extensions.local_runner import validate
from hera_extensions.local_runner.spec import ContainerTemplate
from hera_extensions.local_runner.spec import ScriptTemplate
from hera_extensions.local_runner.spec import build_plan
from hera_extensions.local_runner.spec import load_spec
from hera_extensions.validation import Issue


def plan_issues(workflow) -> list[Issue]:
    _, found = build_plan(load_spec(workflow))
    return found


def test_every_fixture_workflow_is_classified():
    modules = {module.name for module in pkgutil.iter_modules(workflows.__path__)}
    classified = {
        module.__name__.rsplit(".", 1)[-1]
        for module in workflows.SUPPORTED + workflows.DOCKER_SUPPORTED + workflows.UNSUPPORTED
    }

    assert modules == classified


@pytest.mark.parametrize("fixture", workflows.SUPPORTED, ids=lambda module: module.__name__.rsplit(".", 1)[-1])
def test_supported_workflows_have_no_issues(fixture):
    assert plan_issues(fixture.workflow) == []


@pytest.mark.parametrize("fixture", workflows.DOCKER_SUPPORTED, ids=lambda module: module.__name__.rsplit(".", 1)[-1])
def test_docker_workflows_require_runtime_opt_in(fixture):
    manifest = load_spec(fixture.workflow)
    assert validate(manifest)
    assert validate(manifest, container_runtime="docker") == []


def test_lifecycle_hooks_are_accepted_by_default():
    manifest = load_spec(dag_task_results.workflow)
    manifest["spec"]["hooks"] = {"exit": {"template": "main"}}
    main = next(template for template in manifest["spec"]["templates"] if template["name"] == "main")
    task = main["dag"]["tasks"][0]
    task["hooks"] = {"exit": {"template": "main"}}

    assert validate(manifest) == []


def test_script_active_deadline_seconds_is_in_plan():
    plan, issues = build_plan(load_spec(argo_template_timeout.workflow))

    assert issues == []
    assert plan is not None
    assert plan.executables["sleep"].active_deadline_seconds == 1


def test_script_timeout_is_in_plan():
    plan, issues = build_plan(load_spec(argo_template_timeout_duration.workflow))

    assert issues == []
    assert plan is not None
    assert plan.executables["sleep"].timeout_seconds == 3


def test_script_pending_timeout_is_in_plan():
    plan, issues = build_plan(load_spec(argo_pending_timeout.workflow))

    assert issues == []
    assert plan is not None
    assert plan.executables["pending"].pending_timeout_seconds == 0.1


@pytest.mark.parametrize("value", ["0s", "1", "invalid", 1, True])
def test_script_pending_timeout_requires_a_positive_duration_string(value):
    original: dict[str, Any] = argo_pending_timeout.workflow
    manifest = {
        **original,
        "spec": {
            **original["spec"],
            "templates": [
                {**template, "pendingTimeout": value} if template["name"] == "pending" else template
                for template in original["spec"]["templates"]
            ],
        },
    }

    assert "spec.templates[pending].pendingTimeout" in [issue.location for issue in plan_issues(manifest)]


@pytest.mark.parametrize("value", ["0s", "1", "invalid", 1, True])
def test_script_timeout_requires_a_positive_duration_string(value):
    original: dict[str, Any] = argo_template_timeout_duration.workflow
    manifest = {
        **original,
        "spec": {
            **original["spec"],
            "templates": [
                {**template, "timeout": value} if template["name"] == "sleep" else template
                for template in original["spec"]["templates"]
            ],
        },
    }

    assert "spec.templates[sleep].timeout" in [issue.location for issue in plan_issues(manifest)]


def test_workflow_active_deadline_seconds_is_in_plan():
    plan, issues = build_plan(load_spec(argo_workflow_timeout.workflow))

    assert issues == []
    assert plan is not None
    assert plan.active_deadline_seconds == 2


@pytest.mark.parametrize("value", [0, -1, True, "2", 2.5])
def test_workflow_active_deadline_seconds_requires_a_positive_integer(value):
    original: dict[str, Any] = argo_workflow_timeout.workflow
    manifest = {
        **original,
        "spec": {**original["spec"], "activeDeadlineSeconds": value},
    }

    assert "spec.activeDeadlineSeconds" in [issue.location for issue in plan_issues(manifest)]


@pytest.mark.parametrize("value", [0, -1, True, "1", 1.5])
def test_script_active_deadline_seconds_requires_a_positive_integer(value):
    original: dict[str, Any] = argo_template_timeout.workflow
    manifest = {
        **original,
        "spec": {
            **original["spec"],
            "templates": [{**template, "activeDeadlineSeconds": value} for template in original["spec"]["templates"]],
        },
    }

    assert "spec.templates[sleep].activeDeadlineSeconds" in [issue.location for issue in plan_issues(manifest)]


def test_graph_active_deadline_seconds_is_rejected():
    manifest = dag_fan_in.workflow.to_dict()
    main = next(template for template in manifest["spec"]["templates"] if template["name"] == "main")
    main["activeDeadlineSeconds"] = 1

    assert "spec.templates[main].activeDeadlineSeconds" in [issue.location for issue in plan_issues(manifest)]


@pytest.mark.parametrize(("field", "value"), [("timeout", "3s"), ("pendingTimeout", "3s")])
def test_graph_timeouts_are_rejected(field, value):
    manifest = dag_fan_in.workflow.to_dict()
    main = next(template for template in manifest["spec"]["templates"] if template["name"] == "main")
    main[field] = value

    assert f"spec.templates[main].{field}" in [issue.location for issue in plan_issues(manifest)]


@pytest.mark.parametrize("fixture", workflows.UNSUPPORTED, ids=lambda module: module.__name__.rsplit(".", 1)[-1])
def test_unsupported_workflows_have_issues(fixture):
    assert plan_issues(fixture.workflow)


def test_dag_plan_records_dependencies():
    plan, issues = build_plan(load_spec(dag_fan_in.workflow))

    assert issues == []
    assert plan is not None
    assert plan.root.nodes["bottom"].dependencies == {"left", "right"}
    assert plan.root.fail_fast is True


def test_dependencies_list_is_read_as_dependencies():
    plan, _ = build_plan(load_spec(dag_dependencies_list.workflow))

    assert plan is not None
    assert plan.root.nodes["combined"].dependencies == {"left", "right"}


def test_fail_fast_can_be_disabled():
    plan, _ = build_plan(load_spec(dag_fail_fast_disabled.workflow))

    assert plan is not None
    assert plan.root.fail_fast is False


def test_conflicting_fail_fast_values_are_rejected():
    manifest = dag_fail_fast_disabled.workflow.to_dict()
    manifest["spec"]["templates"][0]["failFast"] = True

    assert [issue.location for issue in plan_issues(manifest)] == ["spec.templates[main].failFast"]


def test_steps_plan_makes_each_group_depend_on_the_previous_group():
    plan, _ = build_plan(load_spec(steps_parallel_groups.workflow))

    assert plan is not None
    assert plan.root.reference_prefix == "steps"
    assert plan.root.fail_fast is False
    assert plan.root.nodes["two"].dependencies == {"one"}
    assert plan.root.nodes["three"].dependencies == {"one"}


@pytest.mark.parametrize(
    ("fixture", "location"),
    [
        (unsupported_container_template, "spec.templates[echo].container"),
        (unsupported_depends_operators, "spec.templates[main].dag.tasks[after].depends"),
        (unsupported_nested_result, "spec.templates[main].dag.tasks[use].arguments.parameters[a]"),
        (unsupported_runner_outputs, "spec.templates[identity].script.env"),
        (unsupported_template_recursion, "spec.templates[loop].dag.tasks[again].template"),
        (unsupported_when, "spec.templates[main].dag.tasks[conditional].when"),
        (unsupported_with_items, "spec.templates[main].dag.tasks[looped]"),
    ],
    ids=lambda value: value.__name__.rsplit(".", 1)[-1] if hasattr(value, "__name__") else "",
)
def test_unsupported_features_are_reported_by_location(fixture, location):
    assert location in [issue.location for issue in plan_issues(fixture.workflow)]


def test_when_conditions_require_a_task_result_and_literal():
    manifest = hera_when.workflow.to_dict()
    main = next(template for template in manifest["spec"]["templates"] if template["name"] == "branch")
    heads = next(task for task in main["dag"]["tasks"] if task["name"] == "heads")
    heads["when"] = "{{tasks.flip.outputs.result}} == heads || {{tasks.flip.outputs.result}} == tails"

    issues = plan_issues(manifest)

    assert "spec.templates[branch].dag.tasks[heads].when" in [issue.location for issue in issues]


def test_when_rejects_undeclared_workflow_parameters():
    manifest = hera_when.workflow.to_dict()
    branch = next(template for template in manifest["spec"]["templates"] if template["name"] == "branch")
    task = next(task for task in branch["dag"]["tasks"] if task["name"] == "workflow-side")
    task["when"] = "{{workflow.parameters.unknown}} == heads"

    issues = plan_issues(manifest)

    assert "spec.templates[branch].dag.tasks[workflow-side].when" in [issue.location for issue in issues]


def test_when_rejects_undeclared_input_parameters():
    manifest = hera_when.workflow.to_dict()
    branch = next(template for template in manifest["spec"]["templates"] if template["name"] == "branch")
    task = next(task for task in branch["dag"]["tasks"] if task["name"] == "input-side")
    task["when"] = "{{inputs.parameters.unknown}} == heads"

    issues = plan_issues(manifest)

    assert "spec.templates[branch].dag.tasks[input-side].when" in [issue.location for issue in issues]


def test_expression_when_rejects_an_undeclared_indexed_parameter():
    manifest: dict[str, Any] = copy.deepcopy(argo_expression_when.workflow)
    step = manifest["spec"]["templates"][0]["steps"][0][0]
    step["when"] = "{{=inputs.parameters['not-declared'] == 'example'}}"

    assert any(
        issue.location.endswith(".when") and "undeclared input" in issue.message for issue in plan_issues(manifest)
    )


def test_when_supports_not_equal_comparison():
    plan, issues = build_plan(load_spec(hera_when.workflow))

    assert issues == []
    assert plan is not None
    when = plan.graphs["branch"].nodes["not-tails"].when
    assert when is not None
    assert when.operator == "!="


def test_script_retry_strategy_limit_is_supported_and_bounded():
    plan, issues = build_plan(load_spec(hera_retry_strategy.workflow))

    assert issues == []
    assert plan is not None
    assert plan.executables["retry-script"].retry_limit == 1


def test_script_retry_strategy_rejects_limits_over_ten():
    manifest = hera_retry_strategy.workflow.to_dict()
    script_template = template(manifest, "retry-script")
    script_template["retryStrategy"]["limit"] = "11"

    issues = plan_issues(manifest)

    assert any(issue.location.endswith(".retryStrategy.limit") for issue in issues)


def test_script_retry_strategy_backoff_parses_argo_duration_fields():
    plan, issues = build_plan(load_spec(argo_retry_backoff.workflow))

    assert issues == []
    assert plan is not None
    backoff = plan.executables["retry-script"].retry_backoff
    assert backoff is not None
    assert backoff.duration_seconds == pytest.approx(0.001)
    assert backoff.factor == 2
    assert backoff.cap_seconds == pytest.approx(0.0015)
    assert backoff.max_duration_seconds == pytest.approx(600)
    assert plan.executables["retry-script"].retry_policy == "Always"


def test_script_retry_strategy_requires_a_valid_bounded_backoff():
    manifest = argo_retry_backoff.workflow.to_dict()
    script_template = template(manifest, "retry-script")
    backoff = script_template["retryStrategy"]["backoff"]
    backoff["duration"] = "not-a-duration"
    backoff.pop("cap")
    backoff.pop("maxDuration")

    issues = plan_issues(manifest)
    locations = [issue.location for issue in issues]

    assert any(location.endswith(".retryStrategy.backoff.duration") for location in locations)
    assert any(location.endswith(".retryStrategy.backoff") for location in locations)


def test_script_retry_strategy_requires_a_bounded_limit_and_supported_policy():
    manifest = hera_retry_strategy.workflow.to_dict()
    script_template = template(manifest, "retry-script")
    script_template["retryStrategy"].pop("limit")
    script_template["retryStrategy"]["retryPolicy"] = "OnTransientError"

    issues = plan_issues(manifest)
    locations = [issue.location for issue in issues]

    assert any(location.endswith(".retryStrategy.limit") for location in locations)
    assert any(location.endswith(".retryStrategy.retryPolicy") for location in locations)


def test_steps_when_supports_prior_step_results_inputs_workflow_parameters_and_items():
    plan, issues = build_plan(load_spec(hera_steps_when.workflow))

    assert issues == []
    assert plan is not None
    from_step = plan.root.nodes["from-step"].when
    assert from_step is not None
    assert from_step.reference == "steps.choose.outputs.result"
    from_input = plan.root.nodes["from-input"].when
    assert from_input is not None
    assert from_input.reference == "inputs.parameters.side"
    from_workflow = plan.root.nodes["from-workflow"].when
    assert from_workflow is not None
    assert from_workflow.reference == "workflow.parameters.side"
    item_branch = plan.root.nodes["item-branch[0]"].when
    assert item_branch is not None
    assert item_branch.reference == "item"


def test_workflow_status_succeeded_is_rejected_outside_on_exit():
    manifest = hera_steps_when.workflow.to_dict()
    steps_template = template(manifest, "s")
    step = next(step for group in steps_template["steps"] for step in group if step["name"] == "from-step")
    step["when"] = "{{workflow.status}} == Succeeded"

    issues = plan_issues(manifest)

    assert any(issue.location.endswith(".when") and "only step outputs.result" in issue.message for issue in issues)


def test_steps_when_result_references_require_a_prior_group():
    manifest = hera_steps_when.workflow.to_dict()
    steps_template = template(manifest, "s")
    all_steps = [step for group in steps_template["steps"] for step in group]
    choose = next(step for step in all_steps if step["name"] == "choose")
    conditional = next(step for step in all_steps if step["name"] == "from-step")
    remainder = [step for step in all_steps if step is not choose and step is not conditional]
    steps_template["steps"] = [[choose, conditional], *[[step] for step in remainder]]

    issues = plan_issues(manifest)

    assert any(issue.location.endswith(".when") and "has not run before" in issue.message for issue in issues)


def test_when_supports_static_fanout_item_fields():
    plan, issues = build_plan(load_spec(hera_static_dag_with_items.workflow))

    assert issues == []
    assert plan is not None
    when = plan.graphs["d"].nodes["conditional-items[1]"].when
    assert when is not None
    assert when.reference == "item.state"
    assert when.value == "run"


def test_when_rejects_undeclared_fanout_item_fields():
    manifest = hera_static_dag_with_items.workflow.to_dict()
    dag = next(template for template in manifest["spec"]["templates"] if template["name"] == "d")
    task = next(task for task in dag["dag"]["tasks"] if task["name"] == "conditional-items")
    task["when"] = "{{item.missing}} == run"

    issues = plan_issues(manifest)

    assert any("{{item.missing}} refers to an undeclared item field" in issue.message for issue in issues)


def test_when_rejects_item_references_without_fanout():
    manifest = hera_static_dag_with_items.workflow.to_dict()
    dag = next(template for template in manifest["spec"]["templates"] if template["name"] == "d")
    task = next(task for task in dag["dag"]["tasks"] if task["name"] == "finish")
    task["when"] = "{{item}} == run"

    issues = plan_issues(manifest)

    assert any("unsupported variable {{item}}" in issue.message for issue in issues)


def test_depends_rejects_unimplemented_status_qualifiers():
    manifest = hera_when.workflow.to_dict()
    main = next(template for template in manifest["spec"]["templates"] if template["name"] == "branch")
    handler = next(task for task in main["dag"]["tasks"] if task["name"] == "after-skipped")
    handler["depends"] = "tails.Daemoned"

    issues = plan_issues(manifest)

    assert "spec.templates[branch].dag.tasks[after-skipped].depends" in [issue.location for issue in issues]


def test_steps_with_items_requires_a_static_supported_list():
    manifest = hera_static_fanout.workflow.to_dict()
    template = next(template for template in manifest["spec"]["templates"] if template["name"] == "loop-example")
    step = next(step for group in template["steps"] for step in group)
    step["withItems"] = [float("nan")]

    issues = plan_issues(manifest)

    assert "spec.templates[loop-example].steps[0][print-message-loop-with-items-list].withItems" in [
        issue.location for issue in issues
    ]


@pytest.fixture(params=["dag", "steps"])
def nested_loop_call(request):
    if request.param == "dag":
        manifest = nested_dag.workflow.to_dict()
        main = next(template for template in manifest["spec"]["templates"] if template["name"] == "main")
        call = next(task for task in main["dag"]["tasks"] if task["name"] == "again")
        return manifest, call, "spec.templates[main].dag.tasks", "[again]"
    manifest = nested_steps.workflow.to_dict()
    main = next(template for template in manifest["spec"]["templates"] if template["name"] == "main")
    call = next(step for step in main["steps"][1] if step["name"] == "side")
    return manifest, call, "spec.templates[main].steps", "[side]"


def assert_preflight_rejection(manifest, expected, monkeypatch):
    def unexpected_executor(executor):
        pytest.fail("preflight must reject the workflow before creating an executor")

    monkeypatch.setattr("hera_extensions.local_runner.runner._make_executor", unexpected_executor)
    issues = validate(manifest)
    assert issues[0] == expected
    assert [issue for issue in issues if issue.source == "local"] == [expected]
    with pytest.raises(UnsupportedWorkflowError) as raised:
        run(manifest)
    assert raised.value.issues == issues


@pytest.mark.parametrize("value", [None, [], "invalid"])
def test_with_sequence_requires_an_object(nested_loop_call, monkeypatch, value):
    manifest, call, path, name = nested_loop_call
    call["withSequence"] = value
    if path.endswith(".steps"):
        path += "[1]"
    expected = Issue(location=f"{path}{name}.withSequence", message=f"expected an object, got {type(value).__name__}")
    assert_preflight_rejection(manifest, expected, monkeypatch)


def test_with_sequence_reports_unknown_keys_before_invalid_format(nested_loop_call):
    manifest, call, path, name = nested_loop_call
    call["withSequence"] = {"extra": True, "count": "1", "format": "%s"}
    if path.endswith(".steps"):
        path += "[1]"
    location = f"{path}{name}.withSequence"

    assert plan_issues(manifest) == [
        Issue(location=f"{location}.extra", message="field is not supported by the local runner"),
        Issue(
            location=f"{location}.format", message="only one integer %d or %X directive with literal text is supported"
        ),
    ]


def test_dag_rejects_empty_static_fanout():
    manifest = hera_static_dag_fanout.workflow.to_dict()
    dag = next(template for template in manifest["spec"]["templates"] if template["name"] == "d")
    task = next(task for task in dag["dag"]["tasks"] if task["name"] == "consume")
    task["withParam"] = "[]"
    task["arguments"]["parameters"][0]["value"] = "1"

    assert plan_issues(manifest) == [
        Issue(location="spec.templates[d].dag.tasks[consume].withParam", message="DAG fan-out lists must not be empty"),
    ]


def test_steps_skip_empty_static_fanout_group():
    manifest = hera_static_fanout.workflow.to_dict()
    template = next(template for template in manifest["spec"]["templates"] if template["name"] == "loop-example")
    (first,), (empty,), (next_step,) = template["steps"][:3]
    empty["withItems"] = []

    plan, issues = build_plan(load_spec(manifest))

    assert issues == []
    assert plan is not None
    assert not any(name.startswith(empty["name"]) for name in plan.root.nodes)
    assert plan.root.nodes[f"{next_step['name']}[0]"].dependencies == {f"{first['name']}[{i}]" for i in range(2)}


@pytest.mark.parametrize(
    ("field", "loop", "value"),
    [
        ("withParam", "{{workflow.parameters.loop}}", '["item"]'),
        ("withSequence", {"count": "{{workflow.parameters.loop}}"}, "1"),
        ("withSequence", {"count": "1", "format": "{{workflow.parameters.loop}}"}, "%02d"),
    ],
    ids=["with-param", "sequence-bound", "sequence-format-only"],
)
def test_dynamic_fanout_requires_an_executable_template(nested_loop_call, monkeypatch, field, loop, value):
    manifest, call, path, name = nested_loop_call
    manifest["spec"]["arguments"] = {"parameters": [{"name": "loop", "value": value}]}
    call[field] = loop
    expected = Issue(location=f"{path}{name}", message="fan-out is supported only for Script or Container templates")
    assert_preflight_rejection(manifest, expected, monkeypatch)


def test_steps_with_sequence_limits_expansion_size():
    manifest = hera_static_fanout.workflow.to_dict()
    template = next(template for template in manifest["spec"]["templates"] if template["name"] == "loop-example")
    step = next(
        step for group in template["steps"] for step in group if step["name"] == "print-message-loop-with-sequence-end"
    )
    step["withSequence"] = {"start": "0", "count": "10001"}

    issues = plan_issues(manifest)

    assert any("10,000" in issue.message for issue in issues)


def test_steps_with_dynamic_sequence_count_uses_prior_step_result():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_sequence.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["t2"]
    assert node.with_sequence_sources == {"count": "t1"}
    assert node.dependencies == {"t1"}
    assert node.with_sequence_spec == {"count": "{{steps.t1.outputs.result}}", "start": "0"}


def test_dag_with_dynamic_sequence_uses_workflow_parameter():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_parameter.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["workflow-parameter"]
    assert node.with_sequence_parameters == {"count": "count"}
    assert node.with_sequence_spec == {"count": "{{workflow.parameters.count}}", "start": "200"}


def test_dag_with_dynamic_sequence_uses_declared_input():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_parameter.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["dag-input"]
    assert node.with_sequence_inputs == {"count": "count"}
    assert node.with_sequence_spec == {"count": "{{inputs.parameters.count}}", "start": "200"}


def test_dag_with_two_dynamic_sequence_bounds_use_workflow_parameters():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_parameter.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["workflow-bounds"]
    assert node.with_sequence_parameters == {"count": "count", "start": "start"}
    assert node.with_sequence_spec == {
        "count": "{{workflow.parameters.count}}",
        "start": "{{workflow.parameters.start}}",
    }


def test_dag_with_two_dynamic_sequence_bounds_use_declared_inputs():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_parameter.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["dag-input-bounds"]
    assert node.with_sequence_inputs == {"count": "count", "start": "start"}
    assert node.with_sequence_spec == {
        "count": "{{inputs.parameters.count}}",
        "start": "{{inputs.parameters.start}}",
    }


def test_dag_with_dynamic_sequence_format_uses_workflow_parameter():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_parameter.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["workflow-format"]
    assert node.with_sequence_format_parameter == "format"
    assert node.with_sequence_spec == {
        "count": "3",
        "start": "2",
        "format": "{{workflow.parameters.format}}",
    }


def test_dag_with_dynamic_sequence_format_requires_a_declared_workflow_parameter():
    manifest = hera_dynamic_dag_with_sequence_parameter.workflow.to_dict()
    manifest["spec"]["arguments"]["parameters"] = [
        parameter for parameter in manifest["spec"]["arguments"]["parameters"] if parameter["name"] != "format"
    ]

    issues = plan_issues(manifest)

    assert any(
        issue.location.endswith(".withSequence.format") and "undeclared workflow parameter" in issue.message
        for issue in issues
    )


def test_dag_with_dynamic_sequence_format_uses_ancestor_task_result():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_parameter.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["task-result-format"]
    assert node.with_sequence_format_source == "format-source"
    assert node.with_sequence_spec == {
        "count": "3",
        "start": "2",
        "format": "{{tasks.format-source.outputs.result}}",
    }


def test_dag_with_dynamic_sequence_format_uses_declared_input():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_parameter.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["dag-input-format"]
    assert node.with_sequence_format_input == "format"
    assert node.with_sequence_spec == {
        "count": "3",
        "start": "2",
        "format": "{{inputs.parameters.format}}",
    }


def test_dag_with_dynamic_sequence_format_and_bounds_use_workflow_parameters():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_parameter.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["workflow-bounds-format"]
    assert node.with_sequence_parameters == {"count": "count", "start": "start"}
    assert node.with_sequence_format_parameter == "format"


def test_dag_with_dynamic_sequence_format_and_bounds_use_declared_inputs():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_parameter.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["dag-input-bounds-format"]
    assert node.with_sequence_inputs == {"count": "count", "start": "start"}
    assert node.with_sequence_format_input == "format"


def test_dag_with_dynamic_sequence_format_and_bounds_use_ancestor_results():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_multiple_bounds.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["start-end-range-format"]
    assert node.with_sequence_sources == {"start": "start", "end": "end"}
    assert node.with_sequence_format_source == "format"


def test_dag_with_dynamic_sequence_format_and_bounds_use_mixed_sources():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_parameter.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["mixed-source-bounds-format"]
    assert node.with_sequence_parameters == {"count": "count"}
    assert node.with_sequence_inputs == {"start": "start"}
    assert node.with_sequence_format_source == "format-source"


def test_workflow_on_exit_uses_steps_template():
    plan, issues = build_plan(load_spec(hera_exit_handler.workflow))

    assert issues == []
    assert plan is not None
    assert plan.on_exit is not None
    assert plan.on_exit.name == "exit-handler"
    assert plan.on_exit.kind == "steps"
    assert set(plan.on_exit.nodes) == {"notify", "celebrate", "cry"}
    assert plan.on_exit.nodes["celebrate"].when is not None
    assert plan.on_exit.nodes["celebrate"].when.reference == "workflow.status"


def test_argo_workflow_on_exit_dag_conditions_use_workflow_status():
    plan, issues = build_plan(load_spec(argo_exit_handler_dag.workflow))

    assert issues == []
    assert plan is not None
    assert plan.on_exit is not None
    assert plan.on_exit.kind == "dag"
    celebrate = plan.on_exit.nodes["celebrate"].when
    assert celebrate is not None
    assert celebrate.reference == "workflow.status"
    cry = plan.on_exit.nodes["cry"].when
    assert cry is not None
    assert cry.value == "Failed"
    fail = plan.root.nodes["fail"].when
    assert fail is not None
    assert fail.reference == "workflow.status"
    assert plan.on_exit.nodes["notify"].arguments["status"] == "{{workflow.status}}"
    notify = plan.executables["notify"]
    assert isinstance(notify, ScriptTemplate)
    assert "{{workflow.status}}" in notify.source


def test_argo_workflow_status_is_allowed_in_entrypoint_task_arguments():
    plan, issues = build_plan(load_spec(argo_workflow_status_arguments.workflow))

    assert issues == []
    assert plan is not None
    assert plan.root.nodes["dag-status"].arguments["status"] == "{{workflow.status}}"
    assert plan.graphs["nested-steps"].nodes["step-status"].arguments["status"] == "{{workflow.status}}"


def test_argo_task_and_step_status_when_references_are_supported():
    plan, issues = build_plan(load_spec(argo_task_status_when.workflow))

    assert issues == []
    assert plan is not None
    dag_match = plan.root.nodes["dag-match"].when
    assert dag_match is not None
    assert dag_match.reference == "tasks.produce.status"
    step_match = plan.graphs["steps-template"].nodes["step-match"].when
    assert step_match is not None
    assert step_match.reference == "steps.choose.status"


def test_argo_task_and_step_status_arguments_are_supported():
    plan, issues = build_plan(load_spec(argo_task_status_when.workflow))

    assert issues == []
    assert plan is not None
    assert plan.root.nodes["dag-status-argument"].arguments["status"] == "{{tasks.produce.status}}"
    assert plan.graphs["steps-template"].nodes["step-status-argument"].arguments["status"] == "{{steps.choose.status}}"


def test_argo_task_and_step_status_expression_arguments_are_supported():
    plan, issues = build_plan(load_spec(argo_task_status_when.workflow))

    assert issues == []
    assert plan is not None
    assert plan.root.nodes["dag-expression-status-argument"].arguments["status"] == "{{=tasks.produce.status}}"
    assert (
        plan.graphs["steps-template"].nodes["step-expression-status-argument"].arguments["status"]
        == "{{=steps.choose.status}}"
    )


def test_task_status_expression_argument_requires_a_prior_task():
    manifest: dict[str, Any] = copy.deepcopy(argo_task_status_when.workflow)
    main = next(template for template in manifest["spec"]["templates"] if template["name"] == "main")
    later = next(task for task in main["dag"]["tasks"] if task["name"] == "dag-skip")
    later["name"] = "later"
    task = next(task for task in main["dag"]["tasks"] if task["name"] == "dag-expression-status-argument")
    task["arguments"]["parameters"][0]["value"] = "{{=tasks.later.status}}"

    assert any("has not run before this one" in issue.message for issue in plan_issues(manifest))


def test_task_status_argument_requires_a_prior_task():
    manifest: dict[str, Any] = copy.deepcopy(argo_task_status_when.workflow)
    main = next(template for template in manifest["spec"]["templates"] if template["name"] == "main")
    task = next(task for task in main["dag"]["tasks"] if task["name"] == "dag-status-argument")
    task["arguments"]["parameters"][0]["value"] = "{{tasks.dag-skip.status}}"

    assert any("has not run before this one" in issue.message for issue in plan_issues(manifest))


def test_task_status_when_requires_a_prior_task():
    manifest: dict[str, Any] = copy.deepcopy(argo_task_status_when.workflow)
    main = next(template for template in manifest["spec"]["templates"] if template["name"] == "main")
    task = next(task for task in main["dag"]["tasks"] if task["name"] == "dag-match")
    task["when"] = "{{tasks.dag-skip.status}} == Succeeded"

    assert any("has not run before this one" in issue.message for issue in plan_issues(manifest))


def test_argo_direct_expression_variable_references_are_supported():
    plan, issues = build_plan(load_spec(argo_expression_variable_reference.workflow))

    assert issues == []
    assert plan is not None
    assert plan.root.nodes["emit"].arguments["message"] == "{{=workflow.parameters.message}}"
    printer = plan.executables["print-message"]
    assert isinstance(printer, ScriptTemplate)
    assert printer.source == "print('{{=inputs.parameters.message}}')"


def test_computed_expression_tags_are_rejected():
    original: dict[str, Any] = argo_expression_variable_reference.workflow
    spec = dict(original["spec"])
    templates = []
    for template in spec["templates"]:
        if template["name"] == "main":
            template = dict(template)
            task = dict(template["dag"]["tasks"][0])
            task["arguments"] = {"parameters": [{"name": "message", "value": "{{=workflow.parameters.message + '!'}}"}]}
            template["dag"] = {**template["dag"], "tasks": [task]}
        templates.append(template)
    manifest = {**original, "spec": {**spec, "templates": templates}}

    assert any(
        "only direct variable references and string parameter comparisons" in issue.message
        for issue in plan_issues(manifest)
    )


def test_steps_with_dynamic_sequence_count_uses_workflow_parameter():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_sequence_parameter.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["sequence-param"]
    assert node.with_sequence_parameters == {"count": "count", "start": "start"}
    assert node.with_sequence_spec == {
        "count": "{{workflow.parameters.count}}",
        "start": "{{workflow.parameters.start}}",
    }


def test_steps_with_dynamic_sequence_format_uses_workflow_parameter():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_sequence.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["format-param"]
    assert node.with_sequence_format_parameter == "format"
    assert node.with_sequence_spec == {
        "count": "3",
        "start": "2",
        "format": "{{workflow.parameters.format}}",
    }


def test_steps_with_dynamic_sequence_format_uses_prior_step_result():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_sequence.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["format-result"]
    assert node.with_sequence_format_source == "format-source"
    assert node.with_sequence_spec == {
        "count": "3",
        "start": "2",
        "format": "{{steps.format-source.outputs.result}}",
    }


def test_steps_with_dynamic_sequence_format_and_bounds_use_workflow_parameter():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_sequence_parameter.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["sequence-param-format"]
    assert node.with_sequence_parameters == {"count": "count", "start": "start"}
    assert node.with_sequence_format_parameter == "format"


def test_steps_with_dynamic_sequence_format_and_bounds_use_declared_input():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_sequence_input.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["sequence-input-format"]
    assert node.with_sequence_inputs == {"count": "count", "start": "start"}
    assert node.with_sequence_format_input == "format"


def test_steps_with_dynamic_sequence_format_and_bounds_use_prior_step_results():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_sequence.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["format-result-bounds"]
    assert node.with_sequence_sources == {"count": "t1"}
    assert node.with_sequence_format_source == "format-source"


def test_steps_with_dynamic_sequence_format_and_bounds_use_mixed_sources():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_sequence_input.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["mixed-source-bounds-format"]
    assert node.with_sequence_sources == {"count": "generate-count"}
    assert node.with_sequence_inputs == {"start": "start"}
    assert node.with_sequence_format_parameter == "format"


def test_steps_with_dynamic_sequence_workflow_parameter_must_be_declared():
    manifest = hera_dynamic_steps_with_sequence_parameter.workflow.to_dict()
    manifest["spec"]["arguments"]["parameters"] = []

    issues = plan_issues(manifest)

    assert any(
        issue.location.endswith(".withSequence.count") and "undeclared workflow parameter" in issue.message
        for issue in issues
    )


def test_steps_with_dynamic_sequence_count_uses_declared_input():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_sequence_input.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["sequence-param"]
    assert node.with_sequence_inputs == {"count": "count", "start": "start"}
    assert node.with_sequence_spec == {"count": "{{inputs.parameters.count}}", "start": "{{inputs.parameters.start}}"}


def test_steps_with_dynamic_sequence_format_uses_declared_input():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_sequence_input.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["sequence-format"]
    assert node.with_sequence_format_input == "format"
    assert node.with_sequence_spec == {
        "count": "3",
        "start": "2",
        "format": "{{inputs.parameters.format}}",
    }


def test_dag_with_sequence_rejects_more_than_two_parameter_bounds():
    manifest = hera_dynamic_dag_with_sequence_parameter.workflow.to_dict()
    dag = next(template for template in manifest["spec"]["templates"] if template["name"] == "d")
    task = next(task for task in dag["dag"]["tasks"] if task["name"] == "dag-input")
    task["withSequence"]["start"] = "{{inputs.parameters.start}}"
    task["withSequence"]["end"] = "{{inputs.parameters.start}}"

    issues = plan_issues(manifest)

    assert any("at most two dynamic sequence bounds" in issue.message for issue in issues)


def test_steps_with_dynamic_with_param_uses_prior_step_result():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_param.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["consume"]
    assert node.with_param_from == "generate"
    assert node.dependencies == {"generate"}
    assert node.item is None


def test_steps_with_param_uses_declared_input_json_array():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_param_input.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["test-linux"]
    assert node.with_param_input == "os-list"
    assert node.dependencies == frozenset()
    parameter_node = plan.root.nodes["test-linux-workflow-parameter"]
    assert parameter_node.with_param_parameter == "os-list"
    assert parameter_node.dependencies == {"test-linux"}


def test_steps_with_param_requires_declared_workflow_parameter():
    manifest = hera_dynamic_steps_with_param_input.workflow.to_dict()
    steps = template(manifest, "loop-param-arg-example")
    parameter_step = next(
        step for group in steps["steps"] for step in group if step["name"] == "test-linux-workflow-parameter"
    )
    parameter_step["withParam"] = "{{workflow.parameters.missing-list}}"

    issues = plan_issues(manifest)

    assert any(
        issue.location.endswith(".withParam") and "undeclared workflow parameter" in issue.message for issue in issues
    )


def test_steps_with_dynamic_with_param_requires_a_prior_group_result():
    manifest = hera_dynamic_steps_with_param.workflow.to_dict()
    steps_template = template(manifest, "s")
    all_steps = [step for group in steps_template["steps"] for step in group]
    generated = next(step for step in all_steps if step["name"] == "generate")
    consumed = next(step for step in all_steps if step["name"] == "consume")
    finished = next(step for step in all_steps if step["name"] == "finish")
    steps_template["steps"] = [[generated, consumed], [finished]]

    issues = plan_issues(manifest)

    assert any(issue.location.endswith(".withParam") and "has not run before" in issue.message for issue in issues)


def test_steps_with_dynamic_sequence_bounds_use_prior_step_results():
    plan, issues = build_plan(load_spec(hera_dynamic_steps_with_sequence_bounds.workflow))

    assert issues == []
    assert plan is not None
    start_range = plan.root.nodes["start-range"]
    assert start_range.with_sequence_sources == {"start": "t1"}
    assert start_range.dependencies == {"t1"}
    end_range = plan.root.nodes["end-range"]
    assert end_range.with_sequence_sources == {"end": "t2"}
    assert end_range.dependencies == {"t2"}

    start_end_range = plan.root.nodes["start-end-range"]
    assert start_end_range.with_sequence_sources == {"start": "t3", "end": "t4"}
    assert start_end_range.dependencies == {"t4"}
    start_count_range = plan.root.nodes["start-count-range"]
    assert start_count_range.with_sequence_sources == {"start": "t5", "count": "t6"}
    assert start_count_range.dependencies == {"t6"}


def test_steps_with_dynamic_sequence_count_requires_a_prior_group_result():
    manifest = hera_dynamic_steps_with_sequence.workflow.to_dict()
    steps_template = template(manifest, "s")
    all_steps = [step for group in steps_template["steps"] for step in group]
    generated = next(step for step in all_steps if step["name"] == "t1")
    counted = next(step for step in all_steps if step["name"] == "t2")
    finished = next(step for step in all_steps if step["name"] == "finish")
    steps_template["steps"] = [[generated, counted], [finished]]

    issues = plan_issues(manifest)

    assert any(
        issue.location.endswith(".withSequence.count") and "has not run before" in issue.message for issue in issues
    )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("end", "{{tasks.gen-num.outputs.result}}", "non-negative 64-bit integers"),
        ("format", "%s", "only one integer %d or %X directive"),
    ],
)
def test_steps_with_sequence_rejects_task_result_bounds_and_unsupported_format(field, value, message):
    manifest = hera_static_fanout.workflow.to_dict()
    template = next(template for template in manifest["spec"]["templates"] if template["name"] == "loop-example")
    step = next(
        step for group in template["steps"] for step in group if step["name"] == "print-message-loop-with-sequence-end"
    )
    step["withSequence"][field] = value

    issues = plan_issues(manifest)

    assert any(message in issue.message for issue in issues)


def test_steps_with_param_rejects_dynamic_values():
    manifest = hera_static_fanout.workflow.to_dict()
    template = next(template for template in manifest["spec"]["templates"] if template["name"] == "loop-example")
    step = next(
        step for group in template["steps"] for step in group if step["name"] == "print-message-loop-with-param"
    )
    step["withParam"] = "{{tasks.generate.outputs.result}}"

    issues = plan_issues(manifest)

    assert any(issue.location.endswith(".withParam") for issue in issues)


def test_dag_with_param_accepts_prior_task_result():
    manifest = hera_static_dag_fanout.workflow.to_dict()
    dag = next(template for template in manifest["spec"]["templates"] if template["name"] == "d")
    task = next(task for task in dag["dag"]["tasks"] if task["name"] == "consume")
    task["withParam"] = "{{tasks.generate.outputs.result}}"

    plan, issues = build_plan(load_spec(manifest))

    assert issues == []
    assert plan is not None
    assert plan.root.nodes["consume"].with_param_from == "generate"


def test_dynamic_dag_with_param_uses_prior_task_result():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_fanout.workflow))

    assert issues == []
    assert plan is not None
    assert plan.root.nodes["consume"].with_param_from == "generate"
    assert plan.root.nodes["consume"].dependencies == {"generate"}


def test_dynamic_dag_with_param_uses_workflow_parameter():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_param_input.workflow))

    assert issues == []
    assert plan is not None
    assert plan.root.nodes["workflow-parameter"].with_param_parameter == "os-list"


def test_dynamic_dag_with_param_uses_declared_input():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_param_input.workflow))

    assert issues == []
    assert plan is not None
    assert plan.root.nodes["dag-input"].with_param_input == "os-list"


def test_dynamic_dag_with_param_requires_an_ancestor_result():
    manifest = hera_dynamic_dag_fanout.workflow.to_dict()
    task = next(task for task in template(manifest, "d")["dag"]["tasks"] if task["name"] == "consume")
    task.pop("dependencies", None)
    task.pop("depends", None)

    issues = plan_issues(manifest)

    assert any(issue.location.endswith(".withParam") and "has not run before" in issue.message for issue in issues)


@pytest.mark.parametrize("status", ["AnySucceeded", "AllFailed"])
def test_fanout_statuses_require_a_fanout_task(status):
    manifest = hera_dag_fanout_statuses.workflow.to_dict()
    dag = next(template for template in manifest["spec"]["templates"] if template["name"] == "d")
    task = next(task for task in dag["dag"]["tasks"] if task["name"] == "any-succeeded")
    task["depends"] = f"generate.{status}"

    issues = plan_issues(manifest)

    assert any(f".{status} is only supported for DAG fan-out tasks" in issue.message for issue in issues)


def test_dynamic_dag_with_sequence_count_uses_prior_task_result():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence.workflow))

    assert issues == []
    assert plan is not None
    node = plan.root.nodes["t2"]
    assert node.with_sequence_sources == {"count": "t1"}
    assert node.dependencies == {"t1"}
    assert node.with_sequence_spec == {"count": "{{tasks.t1.outputs.result}}", "start": "0"}


def test_dynamic_dag_with_sequence_count_requires_an_ancestor_result():
    manifest = hera_dynamic_dag_with_sequence.workflow.to_dict()
    task = next(task for task in template(manifest, "d")["dag"]["tasks"] if task["name"] == "t2")
    task.pop("dependencies", None)
    task.pop("depends", None)

    issues = plan_issues(manifest)

    assert any(
        issue.location.endswith(".withSequence.count") and "has not run before" in issue.message for issue in issues
    )


def test_dynamic_dag_with_sequence_bounds_use_task_results():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_bounds.workflow))

    assert issues == []
    assert plan is not None
    for task_name, field in (("start-range", "start"), ("end-range", "end")):
        node = plan.root.nodes[task_name]
        assert node.with_sequence_sources == {field: "t1"}
        assert node.dependencies == {"t1"}


def test_dynamic_dag_with_sequence_multiple_bounds_use_task_results():
    plan, issues = build_plan(load_spec(hera_dynamic_dag_with_sequence_multiple_bounds.workflow))

    assert issues == []
    assert plan is not None
    assert plan.root.nodes["start-end-range"].with_sequence_sources == {"start": "start", "end": "end"}
    assert plan.root.nodes["start-end-range"].dependencies == {"start", "end"}
    assert plan.root.nodes["start-count-range"].with_sequence_sources == {"start": "start", "count": "count"}
    assert plan.root.nodes["start-count-range"].dependencies == {"start", "count"}


def test_dynamic_dag_with_sequence_multiple_bounds_require_ancestor_results():
    manifest = hera_dynamic_dag_with_sequence_multiple_bounds.workflow.to_dict()
    task = next(task for task in template(manifest, "d")["dag"]["tasks"] if task["name"] == "start-end-range")
    task.pop("dependencies", None)
    task.pop("depends", None)

    issues = plan_issues(manifest)

    assert all(
        any(
            issue.location.endswith(f".withSequence.{field}") and "has not run before" in issue.message
            for issue in issues
        )
        for field in ("start", "end")
    )


@pytest.mark.parametrize(("task_name", "field"), [("start-range", "start"), ("end-range", "end")])
def test_dynamic_dag_with_sequence_bounds_require_an_ancestor_result(task_name, field):
    manifest = hera_dynamic_dag_with_sequence_bounds.workflow.to_dict()
    task = next(task for task in template(manifest, "d")["dag"]["tasks"] if task["name"] == task_name)
    task.pop("dependencies", None)
    task.pop("depends", None)

    issues = plan_issues(manifest)

    assert any(
        issue.location.endswith(f".withSequence.{field}") and "has not run before" in issue.message for issue in issues
    )


def test_dag_with_sequence_accepts_dynamic_format_from_ancestor_result():
    manifest = hera_static_dag_with_sequence.workflow.to_dict()
    dag = next(template for template in manifest["spec"]["templates"] if template["name"] == "d")
    task = next(task for task in dag["dag"]["tasks"] if task["name"] == "t2")
    task["withSequence"]["format"] = "{{tasks.t1.outputs.result}}"

    plan, issues = build_plan(load_spec(manifest))

    assert issues == []
    assert plan is not None
    assert plan.root.nodes["t2"].with_sequence_format_source == "t1"


def test_static_object_items_reject_undeclared_field_references():
    manifest = hera_item_field_mapping.workflow.to_dict()
    template = next(template for template in manifest["spec"]["templates"] if template["name"] == "steps")
    step = next(step for group in template["steps"] for step in group)
    step["withItems"][0].pop("key_1")

    issues = plan_issues(manifest)

    assert any("{{item.key_1}} refers to an undeclared item field" in issue.message for issue in issues)


def test_inline_script_return_is_rejected_with_a_hint():
    issues = plan_issues(inline_script_return.workflow)

    assert len(issues) == 1
    assert "cannot return a value" in issues[0].message


def test_runner_script_plan_records_the_entrypoint():
    plan, _ = build_plan(load_spec(runner_script.workflow))

    assert plan is not None
    double = plan.executables["double"]
    describe = plan.executables["describe"]
    assert isinstance(double, ScriptTemplate)
    assert isinstance(describe, ScriptTemplate)
    assert double.entrypoint == "fixtures.runner_scripts:double"
    assert describe.entrypoint == "fixtures.runner_scripts:describe"


@pytest.mark.parametrize(
    "args",
    [
        ["-m", "hera.workflows.runner", "-e", "not an entrypoint"],
        ["-m", "other.runner", "-e", "module:function"],
        ["-m", "hera.workflows.runner", "-e", "module:function", "extra"],
        ["script.py"],
    ],
)
def test_script_args_other_than_hera_runner_are_rejected(args):
    manifest = runner_script.workflow.to_dict()
    manifest["spec"]["templates"][1]["script"]["args"] = args

    assert "spec.templates[double].script.args" in [issue.location for issue in plan_issues(manifest)]


def test_runner_script_with_other_source_is_rejected():
    manifest = runner_script.workflow.to_dict()
    manifest["spec"]["templates"][1]["script"]["source"] = "print(1)"

    assert "spec.templates[double].script.source" in [issue.location for issue in plan_issues(manifest)]


def test_dependency_cycles_are_rejected():
    manifest = dag_fan_in.workflow.to_dict()
    manifest["spec"]["templates"][0]["dag"]["tasks"][0]["depends"] = "bottom"

    assert any("dependency cycle" in issue.message for issue in plan_issues(manifest))


def test_references_to_tasks_that_have_not_run_are_rejected():
    manifest = dag_fan_in.workflow.to_dict()
    del manifest["spec"]["templates"][0]["dag"]["tasks"][3]["depends"]

    messages = [issue.message for issue in plan_issues(manifest)]
    assert any("has not run before this one" in message for message in messages)


def test_missing_required_task_argument_is_rejected():
    manifest = dag_fan_in.workflow.to_dict()
    del manifest["spec"]["templates"][0]["dag"]["tasks"][0]["arguments"]

    assert any("missing argument for required input 'a'" in issue.message for issue in plan_issues(manifest))


def test_other_workflow_kinds_are_rejected():
    manifest = dag_task_results.workflow.to_dict()
    manifest["kind"] = "WorkflowTemplate"

    assert [issue.location for issue in plan_issues(manifest)] == ["kind"]


def test_load_spec_copies_the_manifest():
    manifest = dag_task_results.workflow.to_dict()
    loaded = load_spec(manifest)
    loaded["spec"]["entrypoint"] = "changed"

    assert manifest["spec"]["entrypoint"] == "main"


def test_load_spec_rejects_other_types():
    with pytest.raises(TypeError):
        load_spec(42)


def template(manifest, name):
    return next(t for t in manifest["spec"]["templates"] if t["name"] == name)


def test_nested_plan_keeps_each_template_and_its_own_task_names():
    plan, issues = build_plan(load_spec(nested_dag.workflow))

    assert issues == []
    assert plan is not None
    assert set(plan.graphs) == {"main", "inner"}
    assert plan.is_graph(plan.root.nodes["double"])
    assert not plan.is_graph(plan.root.nodes["seed"])
    inner = plan.graphs["inner"]
    assert [p.name for p in inner.inputs] == ["x"]
    assert inner.nodes["second"].dependencies == {"first"}
    assert inner.nodes["second"].arguments == {"a": "{{tasks.first.outputs.result}}"}


def test_nested_steps_template_uses_steps_references():
    plan, _ = build_plan(load_spec(nested_steps.workflow))

    assert plan is not None
    assert plan.graphs["count"].reference_prefix == "steps"
    assert plan.graphs["pair"].reference_prefix == "tasks"


def test_result_of_a_nested_template_is_rejected_with_a_reason():
    messages = [issue.message for issue in plan_issues(unsupported_nested_result.workflow)]

    assert any(
        "{{tasks.call.outputs.result}}" in message and "has no outputs.result" in message for message in messages
    )


def test_indirect_template_recursion_is_rejected():
    manifest = nested_dag.workflow.to_dict()
    template(manifest, "inner")["dag"]["tasks"][1]["template"] = "main"
    del template(manifest, "inner")["dag"]["tasks"][1]["arguments"]

    messages = [issue.message for issue in plan_issues(manifest)]
    assert any(message.startswith("template recursion: main -> inner -> main") for message in messages)


def test_nested_template_arguments_must_match_its_inputs():
    manifest = nested_dag.workflow.to_dict()
    double = template(manifest, "main")["dag"]["tasks"][1]
    double["arguments"]["parameters"] = [{"name": "y", "value": "1"}]

    locations = {issue.location: issue.message for issue in plan_issues(manifest)}
    assert locations == {
        "spec.templates[main].dag.tasks[double].arguments.parameters[y]": "template 'inner' has no input 'y'",
        "spec.templates[main].dag.tasks[double]": "missing argument for required input 'x'",
    }


def test_nested_template_inputs_are_scoped_to_that_template():
    manifest = nested_dag.workflow.to_dict()
    first = template(manifest, "inner")["dag"]["tasks"][0]
    first["arguments"]["parameters"][0]["value"] = "{{inputs.parameters.missing}}"

    assert [issue.location for issue in plan_issues(manifest)] == [
        "spec.templates[inner].dag.tasks[first].arguments.parameters[a]"
    ]


def test_template_called_twice_is_checked_once():
    manifest = nested_dag.workflow.to_dict()
    template(manifest, "inner")["dag"]["target"] = "second"

    assert [issue.location for issue in plan_issues(manifest)] == ["spec.templates[inner].dag.target"]


def test_argo_continue_on_flags_are_supported():
    plan, issues = build_plan(load_spec(argo_continue_on.workflow))

    assert issues == []
    assert plan is not None
    assert plan.root.nodes["dag-fail"].continue_on_failed
    assert plan.root.nodes["dag-error"].continue_on_error
    assert plan.graphs["steps-template"].nodes["step-fail"].continue_on_failed
    assert plan.graphs["steps-template"].nodes["step-error"].continue_on_error


def test_argo_continue_on_flags_must_be_booleans():
    manifest: dict[str, Any] = copy.deepcopy(argo_continue_on.workflow)
    main = next(template for template in manifest["spec"]["templates"] if template["name"] == "main")
    task = next(task for task in main["dag"]["tasks"] if task["name"] == "dag-fail")
    task["continueOn"]["failed"] = 1

    assert any(
        issue.location.endswith(".continueOn.failed") and "expected a boolean" in issue.message
        for issue in plan_issues(manifest)
    )


def _container_manifest() -> dict[str, Any]:
    return {
        "spec": {
            "entrypoint": "echo",
            "templates": [{"name": "echo", "container": {"image": "alpine:3.22", "command": ["/bin/echo"]}}],
        }
    }


def test_container_plan_is_opt_in_for_reachable_templates_only():
    manifest = load_spec(unsupported_container_template.workflow)
    manifest["spec"]["templates"].append({"name": "unused", "container": {"image": "invalid image"}})

    assert [issue.location for issue in build_plan(manifest)[1]] == ["spec.templates[echo].container"]
    plan, issues = build_plan(manifest, allow_containers=True)

    assert issues == []
    assert plan is not None
    assert set(plan.executables) == {"echo"}
    assert isinstance(plan.executables["echo"], ContainerTemplate)


def test_standalone_container_plan_binds_parameters_and_shares_timeouts_and_retry_policy():
    manifest = _container_manifest()
    manifest["spec"]["onExit"] = "echo"
    manifest["spec"]["arguments"] = {"parameters": [{"name": "prefix", "value": "literal value"}]}
    echo = template(manifest, "echo")
    echo["inputs"] = {"parameters": [{"name": "message", "default": "some text"}]}
    echo["container"]["args"] = ["--", "{{ workflow.parameters.prefix }}:{{inputs.parameters.message}}", ""]
    echo["activeDeadlineSeconds"] = 5
    echo["timeout"] = "3s"
    echo["pendingTimeout"] = "250ms"
    echo["retryStrategy"] = {"limit": "2", "retryPolicy": "OnError", "backoff": {"duration": "1s", "cap": "2s"}}

    plan, issues = build_plan(manifest, allow_containers=True)

    assert issues == []
    assert plan is not None
    assert plan.on_exit is not None
    for graph in (plan.root, plan.on_exit):
        assert graph.kind == "container"
        assert graph.nodes["echo"].arguments == {"message": "{{inputs.parameters.message}}"}
        assert not plan.is_graph(graph.nodes["echo"])
    container = plan.executables["echo"]
    assert isinstance(container, ContainerTemplate)
    assert container.image == "alpine:3.22"
    assert container.command == ("/bin/echo",)
    assert container.args == ("--", "{{ workflow.parameters.prefix }}:{{inputs.parameters.message}}", "")
    assert container.active_deadline_seconds == 5
    assert container.timeout_seconds == 3
    assert container.pending_timeout_seconds == 0.25
    assert container.retry_limit == 2
    assert container.retry_policy == "OnError"
    assert container.retry_backoff is not None
    assert container.retry_backoff.cap_seconds == 2


@pytest.mark.parametrize(
    "path", ["/", "/tmp/../report", "//tmp/report", "/tmp/report/", "/workspace/report", "/proc/info"]
)
def test_container_rejects_nonportable_or_reserved_absolute_artifact_paths(path):
    manifest = _container_manifest()
    echo = template(manifest, "echo")
    echo["outputs"] = {"artifacts": [{"name": "report", "path": path}]}

    issues = validate(manifest, container_runtime="docker")

    assert any(issue.location == "spec.templates[echo].outputs.artifacts[0].path" for issue in issues)


def test_container_absolute_artifacts_do_not_allow_absolute_output_parameters():
    manifest = _container_manifest()
    echo = template(manifest, "echo")
    echo["outputs"] = {"parameters": [{"name": "report", "valueFrom": {"path": "/tmp/report"}}]}

    issues = validate(manifest, container_runtime="docker")

    assert any(issue.location == "spec.templates[echo].outputs.parameters[0].valueFrom.path" for issue in issues)


@pytest.mark.parametrize("kind", ["dag", "steps"])
def test_mixed_plan_binds_container_artifacts_and_named_parameters_in_both_directions(kind):
    manifest = _container_manifest()
    echo = template(manifest, "echo")
    echo["container"]["args"] = ["{{inputs.parameters.message}}"]
    echo["inputs"] = {
        "parameters": [{"name": "message"}],
        "artifacts": [{"name": "incoming", "path": "incoming/data"}],
    }
    echo["outputs"] = {
        "artifacts": [{"name": "data", "path": "outgoing/data"}],
        "parameters": [{"name": "value", "valueFrom": {"path": "outgoing/message"}}],
    }
    producer = {"name": "producer", "script": {"source": "print('ok')"}, "outputs": echo["outputs"]}
    consumer = {"name": "consumer", "script": {"source": "print('ok')"}, "inputs": echo["inputs"]}
    prefix = "tasks" if kind == "dag" else "steps"

    def call(name: str, template_name: str, source: str) -> dict[str, Any]:
        return {
            "name": name,
            "template": template_name,
            "when": f"{{{{{prefix}.{source}.outputs.result}}}} == ok",
            "arguments": {
                "parameters": [{"name": "message", "value": f"{{{{{prefix}.{source}.outputs.parameters.value}}}}"}],
                "artifacts": [{"name": "incoming", "from": f"{{{{{prefix}.{source}.outputs.artifacts.data}}}}"}],
            },
        }

    nodes: list[dict[str, Any]] = [
        {"name": "write", "template": "producer"},
        call("echo", "echo", "write"),
        call("read", "consumer", "echo"),
    ]
    graph: dict[str, Any] = {"name": "main"}
    if kind == "dag":
        nodes[1]["dependencies"] = ["write"]
        nodes[2]["dependencies"] = ["echo"]
        graph["dag"] = {"tasks": nodes}
    else:
        graph["steps"] = [[node] for node in nodes]
    manifest["spec"]["entrypoint"] = "main"
    manifest["spec"]["templates"].extend((producer, consumer, graph))

    plan, issues = build_plan(manifest, allow_containers=True)

    assert issues == []
    assert plan is not None
    assert set(plan.executables) == {"producer", "echo", "consumer"}
    container = plan.executables["echo"]
    assert isinstance(container, ContainerTemplate)
    assert container.input_artifacts[0].path == "incoming/data"
    assert container.output_artifacts[0].path == "outgoing/data"
    assert container.output_parameters[0].path == "outgoing/message"
    for name, previous in (("echo", "write"), ("read", "echo")):
        node = plan.root.nodes[name]
        assert node.dependencies == {previous}
        assert node.artifact_arguments["incoming"].task == previous
        assert node.arguments["message"] == f"{{{{{prefix}.{previous}.outputs.parameters.value}}}}"
        assert node.when is not None
        assert node.when.reference == f"{prefix}.{previous}.outputs.result"


@pytest.mark.parametrize("loop", [{"withItems": ["text"]}, {"withParam": "{{workflow.parameters.messages}}"}])
@pytest.mark.parametrize("kind", ["dag", "steps"])
def test_container_fanout_binds_item_through_a_template_input(loop, kind):
    manifest = _container_manifest()
    echo = template(manifest, "echo")
    echo["container"]["args"] = ["{{inputs.parameters.message}}"]
    echo["inputs"] = {"parameters": [{"name": "message"}]}
    node = {
        "name": "echo",
        "template": "echo",
        "when": "{{item}} == text",
        "arguments": {"parameters": [{"name": "message", "value": "{{item}}"}]},
        **loop,
    }
    graph = {"dag": {"tasks": [node]}} if kind == "dag" else {"steps": [[node]]}
    manifest["spec"]["entrypoint"] = "main"
    manifest["spec"]["arguments"] = {"parameters": [{"name": "messages", "value": '["text"]'}]}
    manifest["spec"]["templates"].append({"name": "main", **graph})

    plan, issues = build_plan(manifest, allow_containers=True)

    assert issues == []
    assert plan is not None
    (leaf,) = plan.root.nodes.values()
    assert leaf.arguments == {"message": "{{item}}"}
    assert leaf.is_dynamic_fanout == ("withParam" in loop)
    assert leaf.when is not None
    assert leaf.when.reference == "item"


@pytest.mark.parametrize("direction", ["inputs", "outputs"])
def test_fanout_container_cannot_consume_or_produce_artifacts(direction):
    manifest = _container_manifest()
    echo = template(manifest, "echo")
    echo[direction] = {"artifacts": [{"name": "data", "path": "data"}]}
    manifest["spec"]["entrypoint"] = "main"
    manifest["spec"]["templates"].append(
        {"name": "main", "dag": {"tasks": [{"name": "echo", "template": "echo", "withItems": ["item"]}]}}
    )

    plan, issues = build_plan(manifest, allow_containers=True)

    assert plan is None
    assert (
        Issue(
            location="spec.templates[main].dag.tasks[echo].withItems",
            message="fan-out tasks and steps cannot consume or produce artifacts",
        )
        in issues
    )


@pytest.mark.parametrize(
    "image", ["alpine", "registry.example:5000/ns/foo_bar:release-1", "busybox@sha256:" + "a" * 64]
)
def test_container_plan_accepts_docker_image_references(image):
    manifest = _container_manifest()
    template(manifest, "echo")["container"]["image"] = image

    plan, issues = build_plan(manifest, allow_containers=True)

    assert issues == []
    assert plan is not None
    assert plan.executables["echo"].image == image


@pytest.mark.parametrize(
    "image",
    [
        None,
        42,
        "",
        "alpine ",
        "https://example.com/alpine",
        "repo/Alpine",
        "repo//alpine",
        "alpine:",
        "alpine@sha256:deadbeef",
        "a" * 64,
        "--flag",
        "{{workflow.parameters.image}}",
    ],
)
def test_container_plan_rejects_invalid_or_templated_image_references(image):
    manifest = _container_manifest()
    template(manifest, "echo")["container"]["image"] = image

    plan, issues = build_plan(manifest, allow_containers=True)

    assert plan is None
    assert [issue.location for issue in issues] == ["spec.templates[echo].container.image"]


@pytest.mark.parametrize(
    ("command", "suffix"),
    [
        (None, ""),
        ("echo", ""),
        ([], ""),
        (["  "], "[0]"),
        (["/bin/"], "[0]"),
        (["{{inputs.parameters.executable}}"], "[0]"),
        (["echo", "{{workflow.parameters.words}}"], "[1]"),
        (["echo", 42], "[1]"),
        (["echo", "a\0b"], "[1]"),
    ],
)
def test_container_requires_a_static_explicit_command(command, suffix):
    manifest = _container_manifest()
    template(manifest, "echo")["container"]["command"] = command

    plan, issues = build_plan(manifest, allow_containers=True)

    assert plan is None
    assert [issue.location for issue in issues] == [f"spec.templates[echo].container.command{suffix}"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("env", [{"name": "VALUE", "value": "1"}]),
        ("workingDir", "/tmp"),
        ("volumeMounts", []),
        ("resources", {}),
        ("securityContext", {}),
        ("imagePullPolicy", "Always"),
    ],
)
def test_container_rejects_fields_without_local_semantics(field, value):
    manifest = _container_manifest()
    template(manifest, "echo")["container"][field] = value

    plan, issues = build_plan(manifest, allow_containers=True)

    assert plan is None
    assert [issue.location for issue in issues] == [f"spec.templates[echo].container.{field}"]


@pytest.mark.parametrize(
    ("args", "suffix", "message"),
    [
        ("not an array", "", "expected an array of strings"),
        ([123], "[0]", "expected a string"),
        (["x\0y"], "[0]", "expected a string"),
        (["{{=inputs.parameters.message}}"], "[0]", "only simple"),
        (["{{workflow.status}}"], "[0]", "only simple"),
        (["{{tasks.previous.outputs.parameters.message}}"], "[0]", "only simple"),
        (["{{steps.previous.outputs.result}}"], "[0]", "only simple"),
        (["{{item}}"], "[0]", "only simple"),
        (["{{inputs.parameters.undeclared}}"], "[0]", "undeclared input"),
        (["{{workflow.parameters.undeclared}}"], "[0]", "undeclared workflow parameter"),
    ],
)
def test_container_args_allow_only_declared_simple_parameter_references(args, suffix, message):
    manifest = _container_manifest()
    echo = template(manifest, "echo")
    echo["inputs"] = {"parameters": [{"name": "message", "default": "content"}]}
    echo["container"]["args"] = args

    plan, issues = build_plan(manifest, allow_containers=True)

    assert plan is None
    (issue,) = issues
    assert issue.location == f"spec.templates[echo].container.args{suffix}"
    assert message in issue.message


@pytest.fixture(params=["script", "container"])
def workspace_manifest(request):
    manifest = _container_manifest()
    allow_containers = request.param == "container"
    if not allow_containers:
        echo = template(manifest, "echo")
        del echo["container"]
        echo["script"] = {"source": "print('ok')"}
    return manifest, allow_containers


@pytest.mark.parametrize("name", ["/tmp/echo", "../echo", ".", "CON", "unsafe,bind", "echo[0]"])
@pytest.mark.parametrize("role", ["entrypoint", "onExit"])
def test_standalone_task_requires_a_safe_directory_even_without_outputs(workspace_manifest, name, role):
    manifest, allow_containers = workspace_manifest
    template(manifest, "echo")["name"] = name
    manifest["spec"][role] = name
    if role == "onExit":
        manifest["spec"]["entrypoint"] = "main"
        manifest["spec"]["templates"].append({"name": "main", "script": {"source": "print('ok')"}})

    plan, issues = build_plan(manifest, allow_containers=allow_containers)

    assert plan is None
    assert [issue.location for issue in issues] == [f"spec.templates[{name}].name"]


def test_task_directory_cannot_alias_the_on_exit_scope(workspace_manifest):
    manifest, allow_containers = workspace_manifest
    manifest["spec"]["entrypoint"] = "main"
    manifest["spec"]["onExit"] = "echo"
    manifest["spec"]["templates"].append({"name": "main", "dag": {"tasks": [{"name": "onEXIT", "template": "echo"}]}})

    plan, issues = build_plan(manifest, allow_containers=allow_containers)

    assert plan is None
    assert [issue.location for issue in issues] == ["spec.templates[main].dag.tasks[onEXIT].name"]


def test_task_directories_cannot_alias_a_sibling(workspace_manifest):
    manifest, allow_containers = workspace_manifest
    manifest["spec"]["entrypoint"] = "main"
    manifest["spec"]["templates"].append(
        {"name": "main", "steps": [[{"name": "echo", "template": "echo"}, {"name": "Echo", "template": "echo"}]]}
    )

    plan, issues = build_plan(manifest, allow_containers=allow_containers)

    assert plan is None
    assert [issue.location for issue in issues] == ["spec.templates[main].steps[Echo].name"]


def test_standalone_container_cannot_bind_input_artifacts():
    manifest = _container_manifest()
    template(manifest, "echo")["inputs"] = {"artifacts": [{"name": "data", "path": "in/data"}]}

    plan, issues = build_plan(manifest, allow_containers=True)

    assert plan is None
    assert [issue.location for issue in issues] == ["spec.templates[echo].inputs.artifacts[data]"]
