import pytest

from hera_extensions.template_tags import StrictTemplate
from hera_extensions.template_tags import TemplateTag
from hera_extensions.template_tags.enum import TemplateTag as EnumTemplateTag
from hera_extensions.template_tags.strict_string import StrictTemplate as StrictString


def test_fixed_template_tags_are_string_compatible():
    assert TemplateTag.WORKFLOW_NAME == "{{workflow.name}}"
    assert str(TemplateTag.WORKFLOW_NAME) == "{{workflow.name}}"


def test_unformatted_template_tags_fail_when_rendered():
    with pytest.raises(ValueError, match="Unformatted template string"):
        str(TemplateTag.INPUT_PARAMETER)

    with pytest.raises(ValueError, match="Unformatted template string"):
        f"{TemplateTag.INPUT_PARAMETER}"

    with pytest.raises(ValueError, match="Unformatted template string"):
        str(StrictTemplate("hello {name}"))


def test_formatting_returns_renderable_strict_template():
    parameter = TemplateTag.INPUT_PARAMETER.format(name="customer")
    step_result = TemplateTag.STEP_OUTPUT_RESULT.format(stepname="fetch")
    task_parameter = TemplateTag.TASK_OUTPUT_PARAMETER.format(taskname="transform", name="count")
    item_field = TemplateTag.ITEM_FIELD.format(fieldname="id")
    timestamp = TemplateTag.WORKFLOW_CREATION_TIMESTAMP_FORMATTED.format(strftimechar="%Y")

    assert isinstance(parameter, StrictTemplate)
    assert str(parameter) == "{{inputs.parameters.customer}}"
    assert str(step_result) == "{{steps.fetch.outputs.result}}"
    assert str(task_parameter) == "{{tasks.transform.outputs.parameters.count}}"
    assert str(item_field) == "{{item.id}}"
    assert str(timestamp) == "{{workflow.creationTimestamp.%Y}}"


def test_parameterized_tags_require_all_format_fields():
    with pytest.raises(KeyError, match="name"):
        TemplateTag.INPUT_PARAMETER.format()

    with pytest.raises(KeyError, match="stepname"):
        TemplateTag.STEP_OUTPUT_RESULT.format()


def test_formatting_allows_fixed_tags_without_parameters():
    tag = TemplateTag.WORKFLOW_NAME.format()

    assert isinstance(tag, StrictTemplate)
    assert str(tag) == "{{workflow.name}}"


def test_submodules_and_package_export_the_same_types():
    assert EnumTemplateTag is TemplateTag
    assert StrictString is StrictTemplate
