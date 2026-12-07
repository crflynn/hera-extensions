from hera_extensions.local_runner.executors.base import SCRIPT_FILE
from hera_extensions.local_runner.executors.base import write_script


def test_write_script_creates_the_task_directory(tmp_path):
    task_dir = tmp_path / "run" / "task"

    script = write_script("print('hi')\n", task_dir)

    assert script == task_dir / SCRIPT_FILE
    assert script.read_text(encoding="utf-8") == "print('hi')\n"
