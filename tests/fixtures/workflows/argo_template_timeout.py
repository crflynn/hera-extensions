"""Argo's template-level timeout example, adapted to a short local script.

https://argo-workflows.readthedocs.io/en/latest/walk-through/timeouts/
"""

workflow = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Workflow",
    "metadata": {"generateName": "argo-template-timeout-"},
    "spec": {
        "entrypoint": "sleep",
        "templates": [
            {
                "name": "sleep",
                "activeDeadlineSeconds": 1,
                "script": {
                    "image": "python:3.11",
                    "command": ["python"],
                    "source": "import time\ntime.sleep(3)\nprint('finished')",
                },
            }
        ],
    },
}
