"""Argo's workflow-level timeout example adapted to local Python scripts.

The exit handler checks that Argo's workflow deadline does not prevent onExit from running.
Source: https://github.com/argoproj/argo-workflows/blob/main/examples/timeouts-workflow.yaml
"""

workflow = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Workflow",
    "metadata": {"generateName": "argo-workflow-timeout-"},
    "spec": {
        "activeDeadlineSeconds": 2,
        "entrypoint": "sleep",
        "onExit": "notify",
        "templates": [
            {
                "name": "sleep",
                "script": {
                    "image": "python:3.11",
                    "command": ["python"],
                    "source": "import time\ntime.sleep(3)",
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
