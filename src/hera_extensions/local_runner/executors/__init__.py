"""Executors run one script template's source and capture its output.

The source is the program that Hera generates for Argo, with `{{...}}` values already substituted.
Both executors use the host Python interpreter, not the image declared by the template.
"""

from hera_extensions.local_runner.executors.base import SCRIPT_FILE
from hera_extensions.local_runner.executors.base import Executor
from hera_extensions.local_runner.executors.base import ProcessOutcome
from hera_extensions.local_runner.executors.in_process import InProcessExecutor
from hera_extensions.local_runner.executors.process import SubprocessExecutor

__all__ = [
    "SCRIPT_FILE",
    "Executor",
    "InProcessExecutor",
    "ProcessOutcome",
    "SubprocessExecutor",
]
