import io

import pytest

from hera_extensions.local_runner.executors.in_process import _exit_code


@pytest.mark.parametrize(("code", "expected"), [(None, 0), (0, 0), (4, 4)])
def test_exit_code_uses_integer_codes(code, expected):
    assert _exit_code(code, io.StringIO()) == expected


def test_exit_code_writes_message_codes_and_returns_one():
    stderr = io.StringIO()

    assert _exit_code("fatal", stderr) == 1
    assert stderr.getvalue() == "fatal\n"
