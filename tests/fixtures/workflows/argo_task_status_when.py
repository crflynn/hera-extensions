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
                            "name": "dag-status-argument",
                            "template": "show-status",
                            "depends": "produce.Succeeded",
                            "arguments": {
                                "parameters": [{"name": "status", "value": "{{tasks.produce.status}}"}]
                            },
                        },
                        {
                            "name": "dag-expression-status-argument",
                            "template": "show-status",
                            "depends": "produce.Succeeded",
                            "arguments": {
                                "parameters": [{"name": "status", "value": "{{=tasks.produce.status}}"}]
                            },
                        },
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
                        {
                            "name": "step-status-argument",
                            "template": "show-status",
                            "arguments": {
                                "parameters": [{"name": "status", "value": "{{steps.choose.status}}"}]
                            },
                        },
                        {
                            "name": "step-expression-status-argument",
                            "template": "show-status",
                            "arguments": {
                                "parameters": [{"name": "status", "value": "{{=steps.choose.status}}"}]
                            },
                        },
                    ],
                ],
            },
            {
                "name": "emit",
                "script": {"image": "python:3.11", "command": ["python"], "source": "print('matched')"},
            },
            {
                "name": "show-status",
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
