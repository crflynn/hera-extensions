"""Fixture workflows, one module per Hera feature.

Each module defines `workflow` and documents the behavior that tests expect from it.
`SUPPORTED` and `DOCKER_SUPPORTED` list modules that the runner accepts without and with Docker opt-in.
`UNSUPPORTED` lists modules it rejects before running.
"""

from fixtures.workflows import argo_continue_on
from fixtures.workflows import argo_exit_handler_dag
from fixtures.workflows import argo_expression_string_comparison
from fixtures.workflows import argo_expression_variable_reference
from fixtures.workflows import argo_expression_when
from fixtures.workflows import argo_pending_timeout
from fixtures.workflows import argo_retry_backoff
from fixtures.workflows import argo_task_status_when
from fixtures.workflows import argo_template_timeout
from fixtures.workflows import argo_template_timeout_duration
from fixtures.workflows import argo_workflow_error_status
from fixtures.workflows import argo_workflow_status_arguments
from fixtures.workflows import argo_workflow_timeout
from fixtures.workflows import dag_dependencies_list
from fixtures.workflows import dag_fail_fast_disabled
from fixtures.workflows import dag_fan_in
from fixtures.workflows import dag_parallel_tasks
from fixtures.workflows import dag_task_failure
from fixtures.workflows import dag_task_results
from fixtures.workflows import hera_complex_deps
from fixtures.workflows import hera_dag_fanout_statuses
from fixtures.workflows import hera_diamond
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
from fixtures.workflows import hera_nested_dag
from fixtures.workflows import hera_nested_steps
from fixtures.workflows import hera_pilot_artifact_passing
from fixtures.workflows import hera_pilot_conditional_dag
from fixtures.workflows import hera_pilot_container_diamond
from fixtures.workflows import hera_pilot_typed_io
from fixtures.workflows import hera_retry_strategy
from fixtures.workflows import hera_static_dag_fanout
from fixtures.workflows import hera_static_dag_with_items
from fixtures.workflows import hera_static_dag_with_sequence
from fixtures.workflows import hera_static_fanout
from fixtures.workflows import hera_status_failure
from fixtures.workflows import hera_status_success
from fixtures.workflows import hera_steps_when
from fixtures.workflows import hera_task_result
from fixtures.workflows import hera_when
from fixtures.workflows import inline_script_return
from fixtures.workflows import input_parameter_defaults
from fixtures.workflows import nested_dag
from fixtures.workflows import nested_failure
from fixtures.workflows import nested_steps
from fixtures.workflows import runner_script
from fixtures.workflows import runner_script_failure
from fixtures.workflows import script_entrypoint
from fixtures.workflows import steps_failure
from fixtures.workflows import steps_parallel_groups
from fixtures.workflows import unsupported_container_template
from fixtures.workflows import unsupported_depends_operators
from fixtures.workflows import unsupported_nested_result
from fixtures.workflows import unsupported_runner_outputs
from fixtures.workflows import unsupported_template_recursion
from fixtures.workflows import unsupported_when
from fixtures.workflows import unsupported_with_items
from fixtures.workflows import workflow_parameters

SUPPORTED = [
    argo_continue_on,
    argo_expression_string_comparison,
    argo_expression_variable_reference,
    argo_expression_when,
    argo_exit_handler_dag,
    argo_retry_backoff,
    argo_pending_timeout,
    argo_task_status_when,
    argo_template_timeout,
    argo_template_timeout_duration,
    argo_workflow_error_status,
    argo_workflow_status_arguments,
    argo_workflow_timeout,
    dag_dependencies_list,
    dag_fail_fast_disabled,
    dag_fan_in,
    dag_parallel_tasks,
    dag_task_failure,
    dag_task_results,
    hera_complex_deps,
    hera_item_field_mapping,
    hera_dag_fanout_statuses,
    hera_dynamic_dag_fanout,
    hera_dynamic_dag_with_param_input,
    hera_dynamic_dag_with_sequence,
    hera_dynamic_dag_with_sequence_bounds,
    hera_dynamic_dag_with_sequence_parameter,
    hera_dynamic_dag_with_sequence_multiple_bounds,
    hera_dynamic_steps_with_param,
    hera_dynamic_steps_with_sequence,
    hera_dynamic_steps_with_sequence_bounds,
    hera_dynamic_steps_with_sequence_parameter,
    hera_dynamic_steps_with_sequence_input,
    hera_exit_handler,
    hera_dynamic_steps_with_param_input,
    hera_diamond,
    hera_nested_dag,
    hera_nested_steps,
    hera_pilot_conditional_dag,
    hera_pilot_typed_io,
    hera_retry_strategy,
    hera_static_dag_fanout,
    hera_static_dag_with_items,
    hera_static_dag_with_sequence,
    hera_static_fanout,
    hera_status_failure,
    hera_status_success,
    hera_task_result,
    hera_steps_when,
    hera_when,
    input_parameter_defaults,
    nested_dag,
    nested_failure,
    nested_steps,
    runner_script,
    runner_script_failure,
    script_entrypoint,
    steps_failure,
    steps_parallel_groups,
    workflow_parameters,
]

DOCKER_SUPPORTED = [
    hera_pilot_artifact_passing,
    hera_pilot_container_diamond,
]

UNSUPPORTED = [
    inline_script_return,
    unsupported_container_template,
    unsupported_depends_operators,
    unsupported_nested_result,
    unsupported_runner_outputs,
    unsupported_template_recursion,
    unsupported_when,
    unsupported_with_items,
]
