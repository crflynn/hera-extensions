import json
from pathlib import Path

import fixtures.runner_scripts
import pytest

from hera_extensions.local_runner.constructors import import_root
from hera_extensions.local_runner.constructors import runner_entrypoint
from hera_extensions.local_runner.constructors import runner_source


def test_runner_entrypoint_reads_the_args_that_hera_writes():
    assert runner_entrypoint(["-m", "hera.workflows.runner", "-e", "pkg.mod:func"]) == "pkg.mod:func"


@pytest.mark.parametrize(
    "args",
    [
        None,
        "-m hera.workflows.runner -e pkg.mod:func",
        ["-m", "hera.workflows.runner", "-e"],
        ["-m", "hera.workflows.runner", "--entrypoint", "pkg.mod:func"],
        ["-m", "hera.workflows.runner", "-e", "pkg.mod"],
        ["-m", "hera.workflows.runner", "-e", "pkg.mod:func; import os"],
    ],
)
def test_runner_entrypoint_rejects_other_args(args):
    assert runner_entrypoint(args) is None


def test_import_root_is_the_directory_a_loaded_module_was_imported_from():
    tests_dir = Path(fixtures.runner_scripts.__file__).resolve().parents[1]

    assert import_root("fixtures.runner_scripts") == tests_dir
    assert import_root("fixtures") == tests_dir


def test_import_root_is_none_for_a_module_that_is_not_loaded():
    assert import_root("not_a_loaded_module") is None


def test_runner_source_writes_inputs_and_runs_the_hera_runner():
    source = runner_source("fixtures.runner_scripts:double", {"a": "3", "label": 'say "hi"'})

    compile(source, "<launcher>", "exec")
    assert repr(json.dumps([{"name": "a", "value": "3"}, {"name": "label", "value": 'say "hi"'}])) in source
    assert "'-e', 'fixtures.runner_scripts:double', 'inputs.json'" in source
    assert repr(str(Path(fixtures.runner_scripts.__file__).resolve().parents[1])) in source
