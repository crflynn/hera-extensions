"""Argo's Error workflow-status behavior, adapted from the exit-handler and timeout docs.

https://argo-workflows.readthedocs.io/en/latest/walk-through/exit-handlers/
https://argo-workflows.readthedocs.io/en/latest/dag-and-steps-execution/
"""

workflow = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Workflow",
    "metadata": {"generateName": "argo-workflow-error-status-"},
    "spec": {
        "entrypoint": "main",
        "onExit": "on-exit",
        "templates": [
            {
                "name": "main",
                "dag": {"tasks": [{"name": "sleep", "template": "sleep"}]},
            },
            {
                "name": "sleep",
                "timeout": "1s",
                "script": {
                    "image": "python:3.11",
                    "command": ["python"],
                    "source": "import time\ntime.sleep(3)\nprint('finished')",
                },
            },
            {
                "name": "on-exit",
                "dag": {
                    "tasks": [
                        {
                            "name": "notify",
                            "template": "report-status",
                            "arguments": {
                                "parameters": [{"name": "status", "value": "{{workflow.status}}"}]
                            },
                        },
                        {"name": "error", "template": "branch-error", "when": "{{workflow.status}} == Error"},
                        {"name": "failed", "template": "branch-failed", "when": "{{workflow.status}} == Failed"},
                        {
                            "name": "succeeded",
                            "template": "branch-succeeded",
                            "when": "{{workflow.status}} == Succeeded",
                        },
                    ]
                },
            },
            {
                "name": "report-status",
                "inputs": {"parameters": [{"name": "status"}]},
                "script": {
                    "image": "python:3.11",
                    "command": ["python"],
                    "source": "print('{{inputs.parameters.status}}')",
                },
            },
            {
                "name": "branch-error",
                "script": {"image": "python:3.11", "command": ["python"], "source": "print('error')"},
            },
            {
                "name": "branch-failed",
                "script": {"image": "python:3.11", "command": ["python"], "source": "print('failed')"},
            },
            {
                "name": "branch-succeeded",
                "script": {"image": "python:3.11", "command": ["python"], "source": "print('succeeded')"},
            },
        ],
    },
}
