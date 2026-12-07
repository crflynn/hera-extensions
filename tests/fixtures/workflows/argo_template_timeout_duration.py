"""Argo's documented template timeout behavior, adapted for local Script execution.

https://argo-workflows.readthedocs.io/en/latest/dag-and-steps-execution/
"""

workflow = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Workflow",
    "metadata": {"generateName": "argo-template-timeout-"},
    "spec": {
        "entrypoint": "sleep",
        "onExit": "notify",
        "templates": [
            {
                "name": "sleep",
                "timeout": "3s",
                "script": {
                    "image": "python:3.11",
                    "command": ["python"],
                    "source": "import time\ntime.sleep(5)\nprint('finished')",
                },
            },
            {
                "name": "notify",
                "script": {
                    "image": "python:3.11",
                    "command": ["python"],
                    "source": "print('{{workflow.status}}')",
                },
            },
        ],
    },
}
