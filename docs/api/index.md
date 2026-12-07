# API reference

These pages are generated from the docstrings in `src/hera_local_runner/`.
Each page covers one module.

| Page | Module | Contents |
| --- | --- | --- |
| [Runner](runner.md) | `hera_local_runner.runner` | `run()` and `validate()` |
| [Results](results.md) | `hera_local_runner.results` | `WorkflowResult`, `TaskResult`, and `Phase` |
| [Exceptions](exceptions.md) | `hera_local_runner.exceptions` | `Issue` and the exception classes |
| [Validation](validation.md) | `hera_local_runner.validation` | Offline Argo and Kubernetes checks, and `ValidationSettings` |
| [Executors](executors.md) | `hera_local_runner.executors` | The `Executor` protocol and the built-in executors |
| [Helm](helm.md) | `hera_local_runner.helm` | Helm expressions and the Hera `CronWorkflowTemplate` extension |

Import everything except `Executor` and `ProcessOutcome` from `hera_local_runner`:
Import the runner and validation API from `hera_local_runner`, and the Helm API from its submodule:

```python
from hera_local_runner import Phase, UnsupportedWorkflowError, ValidationSettings, run, validate, validate_kubernetes
from hera_local_runner.executors import Executor, ProcessOutcome
from hera_local_runner.helm import ArgoExpression, CronWorkflowTemplate, HelmExpression
```
