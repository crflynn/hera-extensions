"""Argo task and step status variables, adapted from the variable reference.

https://argo-workflows.readthedocs.io/en/latest/variables/
"""

workflow = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Workflow",
    "metadata": {"generateName": "argo-task-status-when-"},
    "spec": {
        "entrypoint": "main",
        "templates": [
            {
                "name": "main",
                "dag": {
                    "tasks": [
                        {"name": "produce", "template": "emit"},
                        {
                            "name": "dag-match",
                            "template": "emit",
                            "depends": "produce.Succeeded",
                            "when": "{{tasks.produce.status}} == Succeeded",
                        },
                        {
                            "name": "dag-skip",
                            "template": "emit",
                            "depends": "produce.Succeeded",
                            "when": "{{tasks.produce.status}} == Failed",
                        },
                        {"name": "steps-container", "template": "steps-template"},
                    ]
                },
            },
            {
                "name": "steps-template",
                "steps": [
                    [{"name": "choose", "template": "emit"}],
                    [
                        {
                            "name": "step-match",
                            "template": "emit",
                            "when": "{{steps.choose.status}} == Succeeded",
                        },
                        {
                            "name": "step-skip",
                            "template": "emit",
                            "when": "{{steps.choose.status}} == Failed",
                        },
                    ],
                ],
            },
            {
                "name": "emit",
                "script": {"image": "python:3.11", "command": ["python"], "source": "print('matched')"},
            },
        ],
    },
}
