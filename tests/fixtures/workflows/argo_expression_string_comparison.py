"""Adapt Argo's quoted-parameter comparison to Script source and DAG arguments.

https://argo-workflows.readthedocs.io/en/latest/walk-through/conditionals/#nested-quotes
"""

workflow = {
    "apiVersion": "argoproj.io/v1alpha1",
    "kind": "Workflow",
    "metadata": {"generateName": "argo-expression-comparison-"},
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
                                "parameters": [
                                    {"name": "message", "value": "{{=workflow.parameters.message == 'hello'}}"}
                                ]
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
                    "source": """print('{{=inputs.parameters.message != "true"}}')""",
                },
            },
        ],
    },
}
