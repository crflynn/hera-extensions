"""Argo's documented pendingTimeout behavior, adapted to the local executor queue.

https://argo-workflows.readthedocs.io/en/latest/dag-and-steps-execution/
https://argo-workflows.readthedocs.io/en/latest/fields/
"""

workflow = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Workflow",
    "metadata": {"generateName": "argo-pending-timeout-"},
    "spec": {
        "entrypoint": "main",
        "templates": [
            {
                "name": "main",
                "failFast": False,
                "dag": {
                    "tasks": [
                        {"name": "a-slow", "template": "slow"},
                        {"name": "b-pending", "template": "pending"},
                    ]
                },
            },
            {
                "name": "slow",
                "script": {
                    "image": "python:3.11",
                    "command": ["python"],
                    "source": "import time\ntime.sleep(0.5)\nprint('finished')",
                },
            },
            {
                "name": "pending",
                "pendingTimeout": "100ms",
                "script": {
                    "image": "python:3.11",
                    "command": ["python"],
                    "source": "print('started')",
                },
            },
        ],
    },
}
