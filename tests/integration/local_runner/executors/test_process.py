import threading
import time

from hera_extensions.local_runner.executors.process import SubprocessExecutor


def test_runs_source_in_the_task_directory(tmp_path):
    outcome = SubprocessExecutor().run("import os\nprint(os.getcwd())\n", tmp_path / "task")

    assert outcome.exit_code == 0
    assert outcome.stdout.strip() == str((tmp_path / "task").resolve())


def test_cancel_terminates_running_processes(tmp_path):
    executor = SubprocessExecutor()
    outcomes = []
    thread = threading.Thread(
        target=lambda: outcomes.append(executor.run("import time\ntime.sleep(30)\n", tmp_path / "slow"))
    )
    thread.start()
    deadline = time.monotonic() + 5
    while not executor._processes and time.monotonic() < deadline:
        time.sleep(0.01)

    executor.cancel()
    thread.join(timeout=10)

    assert not thread.is_alive()
    assert outcomes[0].exit_code != 0


def test_cancelled_executor_does_not_start_new_tasks(tmp_path):
    executor = SubprocessExecutor()
    executor.cancel()

    outcome = executor.run("print('never')\n", tmp_path / "task")

    assert outcome.exit_code == -1
    assert outcome.stdout == ""
