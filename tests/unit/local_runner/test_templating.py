import pytest

from hera_extensions.local_runner import templating


def test_references_strip_whitespace():
    assert templating.references("a {{ inputs.parameters.x }} b {{tasks.t.outputs.result}}") == [
        "inputs.parameters.x",
        "tasks.t.outputs.result",
    ]


@pytest.mark.parametrize(
    ("reference", "expected"),
    [
        ("inputs.parameters.x", ("input", "x")),
        ("workflow.parameters.log-dir", ("workflow", "log-dir")),
        ("tasks.first.outputs.result", ("tasks", "first", "result")),
        ("steps.one.outputs.result", ("steps", "one", "result")),
        ("tasks.first.outputs.parameters.p", ("tasks", "first", "parameter", "p")),
        ("steps.one.outputs.parameters.p", ("steps", "one", "parameter", "p")),
        ("workflow.name", None),
        ("item", None),
    ],
)
def test_classify(reference, expected):
    assert templating.classify(reference) == expected


def test_substitute_replaces_known_references():
    values = {"inputs.parameters.x": "1"}
    assert templating.substitute("x={{ inputs.parameters.x }}", values.__getitem__) == "x=1"


def test_substitute_rejects_unknown_references():
    values: dict[str, str] = {}
    with pytest.raises(templating.TemplateError, match="unresolved"):
        templating.substitute("{{inputs.parameters.y}}", values.__getitem__)


@pytest.mark.parametrize(("value", "expected"), [("text", "text"), (3, "3"), (True, "true"), ([1, 2], "[1, 2]")])
def test_parameter_value_encodes_like_hera(value, expected):
    assert templating.parameter_value(value) == expected
