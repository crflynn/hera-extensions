import os
import sys

from hera_extensions.local_runner.executors.in_process import InProcessExecutor


def test_captures_output_and_restores_interpreter_state(tmp_path):
    cwd, path, argv = os.getcwd(), list(sys.path), list(sys.argv)
    source = "import os, sys\nprint(os.getcwd())\nprint('warn', file=sys.stderr)\nsys.path.append('extra')\n"

    outcome = InProcessExecutor().run(source, tmp_path / "task")

    assert outcome.exit_code == 0
    assert outcome.stdout.strip() == str((tmp_path / "task").resolve())
    assert outcome.stderr == "warn\n"
    assert (os.getcwd(), sys.path, sys.argv) == (cwd, path, argv)


def test_exception_is_reported_with_the_script_path(tmp_path):
    outcome = InProcessExecutor().run("raise ValueError('bad')\n", tmp_path / "task")

    assert outcome.exit_code == 1
    assert "script.py" in outcome.stderr
    assert "ValueError: bad" in outcome.stderr
