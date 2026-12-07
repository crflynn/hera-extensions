from hera_extensions.local_runner.exceptions import UnsupportedWorkflowError
from hera_extensions.validation import Issue


def test_issue_string_includes_location():
    assert str(Issue(location="spec.entrypoint", message="missing")) == "spec.entrypoint: missing"


def test_unsupported_workflow_error_lists_every_issue():
    issues = [Issue(location="a", message="one"), Issue(location="b", message="two")]
    error = UnsupportedWorkflowError(issues)

    assert error.issues == issues
    assert "2 issue(s)" in str(error)
    assert "  - a: one" in str(error)
    assert "  - b: two" in str(error)
