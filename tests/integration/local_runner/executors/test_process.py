import os
import threading
import time

import pytest

from hera_extensions.local_runner.executors.process import SubprocessExecutor


def test_runs_source_in_the_task_directory(tmp_path):
    outcome = SubprocessExecutor().run("import os\nprint(os.getcwd())\n", tmp_path / "task")

    assert outcome.exit_code == 0
    assert outcome.stdout.strip() == str((tmp_path / "task").resolve())


@pytest.mark.skipif(os.name != "posix", reason="process-group cleanup is POSIX-specific")
def test_timeout_stops_descendant_holding_captured_pipes(tmp_path):
    source = (
        "import subprocess, sys, time\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
        "print('started', flush=True)\n"
        "time.sleep(30)\n"
    )
    started = time.monotonic()

    outcome = SubprocessExecutor().run_with_timeout(source, tmp_path / "task", timeout_seconds=0.2)

    assert time.monotonic() - started < 8
    assert outcome.timed_out
    assert outcome.exit_code != 0
    assert outcome.stdout.strip() == "started"


@pytest.mark.skipif(os.name != "posix", reason="process-group cleanup is POSIX-specific")
def test_cancel_stops_descendant_holding_captured_pipes(tmp_path):
    source = (
        "import subprocess, sys, time\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
        "print('started', flush=True)\n"
        "time.sleep(30)\n"
    )
    executor = SubprocessExecutor()
    outcomes = []
    thread = threading.Thread(target=lambda: outcomes.append(executor.run(source, tmp_path / "task")))
    started = time.monotonic()
    thread.start()
    deadline = started + 5
    while not executor._processes and time.monotonic() < deadline:
        time.sleep(0.01)

    executor.cancel()
    thread.join(timeout=8)

    assert not thread.is_alive()
    assert outcomes[0].exit_code != 0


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
