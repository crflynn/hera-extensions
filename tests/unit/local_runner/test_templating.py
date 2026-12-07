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
        ("tasks.first.outputs.parameters.p", None),
        ("workflow.name", None),
        ("item", None),
    ],
)
def test_classify(reference, expected):
    assert templating.classify(reference) == expected


def test_substitute_replaces_known_references():
    assert templating.substitute("x={{ inputs.parameters.x }}", {"inputs.parameters.x": "1"}) == "x=1"


def test_substitute_rejects_unknown_references():
    with pytest.raises(templating.TemplateError, match="unresolved"):
        templating.substitute("{{inputs.parameters.y}}", {})


@pytest.mark.parametrize(("value", "expected"), [("text", "text"), (3, "3"), (True, "true"), ([1, 2], "[1, 2]")])
def test_parameter_value_encodes_like_hera(value, expected):
    assert templating.parameter_value(value) == expected
