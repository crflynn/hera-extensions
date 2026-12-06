"""Run a documented subset of Hera workflows locally without Argo or Kubernetes."""

from hera_local_runner.exceptions import Issue
from hera_local_runner.exceptions import LocalRunnerError
from hera_local_runner.exceptions import UnsupportedWorkflowError
from hera_local_runner.exceptions import WorkflowArgumentError
from hera_local_runner.executors import InProcessExecutor
from hera_local_runner.executors import SubprocessExecutor
from hera_local_runner.results import Phase
from hera_local_runner.results import TaskResult
from hera_local_runner.results import WorkflowResult
from hera_local_runner.runner import run
from hera_local_runner.runner import validate

__version__ = "0.1.0"

__all__ = [
    "InProcessExecutor",
    "Issue",
    "LocalRunnerError",
    "Phase",
    "SubprocessExecutor",
    "TaskResult",
    "UnsupportedWorkflowError",
    "WorkflowArgumentError",
    "WorkflowResult",
    "run",
    "validate",
]
