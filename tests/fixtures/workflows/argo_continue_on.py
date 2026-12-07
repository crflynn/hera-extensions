"""Argo ContinueOn.failed and ContinueOn.error behavior for DAG and Steps tasks.

https://argo-workflows.readthedocs.io/en/latest/dag-and-steps-execution/
https://argo-workflows.readthedocs.io/en/latest/fields/#continueon
"""

workflow = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Workflow",
    "metadata": {"generateName": "argo-continue-on-"},
    "spec": {
        "entrypoint": "main",
        "templates": [
            {
                "name": "main",
                "dag": {
                    "tasks": [
                        {
                            "name": "dag-fail",
                            "template": "fail",
                            "continueOn": {"failed": True},
                        },
                        {
                            "name": "dag-after-fail",
                            "template": "continue",
                            "dependencies": ["dag-fail"],
                        },
                        {
                            "name": "dag-error",
                            "template": "error",
                            "continueOn": {"error": True},
                        },
                        {
                            "name": "dag-after-error",
                            "template": "continue",
                            "dependencies": ["dag-error"],
                        },
                        {
                            "name": "steps-container",
                            "template": "steps-template",
                            "dependencies": ["dag-after-fail", "dag-after-error"],
                        },
                    ]
                },
            },
            {
                "name": "steps-template",
                "steps": [
                    [{"name": "step-fail", "template": "fail", "continueOn": {"failed": True}}],
                    [{"name": "step-after-fail", "template": "continue"}],
                    [{"name": "step-error", "template": "error", "continueOn": {"error": True}}],
                    [{"name": "step-after-error", "template": "continue"}],
                ],
            },
            {
                "name": "fail",
                "script": {"image": "python:3.11", "command": ["python"], "source": "raise SystemExit(1)"},
            },
            {
                "name": "error",
                "activeDeadlineSeconds": 1,
                "script": {"image": "python:3.11", "command": ["python"], "source": "print('completed')"},
            },
            {
                "name": "continue",
                "script": {"image": "python:3.11", "command": ["python"], "source": "print('continued')"},
            },
        ],
    },
}
