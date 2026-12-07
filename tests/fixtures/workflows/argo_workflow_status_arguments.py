"""Argo's workflow-status variable behavior, adapted to DAG and Steps arguments.

https://argo-workflows.readthedocs.io/en/latest/walk-through/exit-handlers/
"""

workflow = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Workflow",
    "metadata": {"generateName": "argo-workflow-status-arguments-"},
    "spec": {
        "entrypoint": "main",
        "templates": [
            {
                "name": "main",
                "dag": {
                    "tasks": [
                        {
                            "name": "dag-status",
                            "template": "print-status",
                            "arguments": {"parameters": [{"name": "status", "value": "{{workflow.status}}"}]},
                        },
                        {
                            "name": "steps-status",
                            "template": "nested-steps",
                            "arguments": {"parameters": [{"name": "status", "value": "{{workflow.status}}"}]},
                        },
                    ]
                },
            },
            {
                "name": "nested-steps",
                "inputs": {"parameters": [{"name": "status"}]},
                "steps": [
                    [
                        {
                            "name": "step-status",
                            "template": "print-status",
                            "arguments": {"parameters": [{"name": "status", "value": "{{workflow.status}}"}]},
                        }
                    ]
                ],
            },
            {
                "name": "print-status",
                "inputs": {"parameters": [{"name": "status"}]},
                "script": {
                    "image": "python:3.11",
                    "command": ["python"],
                    "source": "print('{{inputs.parameters.status}}')",
                },
            },
        ],
    },
}
