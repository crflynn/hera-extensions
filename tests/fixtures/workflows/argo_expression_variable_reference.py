"""Argo direct variable expressions, adapted from the workflow variable examples.

https://argo-workflows.readthedocs.io/en/latest/variables/
"""

workflow = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Workflow",
    "metadata": {"generateName": "argo-expression-variable-"},
    "spec": {
        "entrypoint": "main",
        "arguments": {"parameters": [{"name": "message", "value": "hello"}]},
        "templates": [
            {
                "name": "main",
                "dag": {
                    "tasks": [
                        {
                            "name": "emit",
                            "template": "print-message",
                            "arguments": {
                                "parameters": [{"name": "message", "value": "{{=workflow.parameters.message}}"}]
                            },
                        }
                    ]
                },
            },
            {
                "name": "print-message",
                "inputs": {"parameters": [{"name": "message"}]},
                "script": {
                    "image": "python:3.11",
                    "command": ["python"],
                    "source": "print('{{=inputs.parameters.message}}')",
                },
            },
        ],
    },
}
