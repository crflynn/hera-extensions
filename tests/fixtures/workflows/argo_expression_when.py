"""Argo's quote-safe `when` example with Python Script targets.

https://argo-workflows.readthedocs.io/en/latest/walk-through/conditionals/#nested-quotes
"""

workflow = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Workflow",
    "metadata": {"generateName": "argo-expression-when-"},
    "spec": {
        "entrypoint": "main",
        "arguments": {"parameters": [{"name": "may-contain-quotes", "value": "example"}]},
        "templates": [
            {
                "name": "main",
                "inputs": {"parameters": [{"name": "may-contain-quotes"}]},
                "steps": [
                    [
                        {
                            "name": "matches",
                            "template": "emit",
                            "when": "{{=inputs.parameters['may-contain-quotes'] == 'example'}}",
                        },
                        {"name": "dag", "template": "dag"},
                    ]
                ],
            },
            {
                "name": "dag",
                "dag": {
                    "tasks": [
                        {
                            "name": "differs",
                            "template": "emit",
                            "when": "{{=workflow.parameters['may-contain-quotes'] != 'example'}}",
                        }
                    ]
                },
            },
            {
                "name": "emit",
                "script": {"image": "python:3.11", "command": ["python"], "source": "print('selected')"},
            },
        ],
    },
}
