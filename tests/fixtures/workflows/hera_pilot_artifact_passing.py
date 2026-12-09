"""Adapted from the Hera example pinned in the local runner adoption pilot.

Source: https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/upstream/artifact_passing.py
"""

from hera.workflows import Artifact
from hera.workflows import Container
from hera.workflows import Step
from hera.workflows import Steps
from hera.workflows import Workflow

with Workflow(generate_name="artifact-passing-", entrypoint="artifact-example") as workflow:
    hello_world_to_file = Container(
        name="hello-world-to-file",
        image="busybox:1.37",
        command=["sh", "-c"],
        args=["echo hello world | tee hello_world.txt"],
        outputs=[Artifact(name="hello-art", path="hello_world.txt")],
    )
    print_message_from_file = Container(
        name="print-message-from-file",
        image="busybox:1.37",
        command=["cat"],
        args=["message"],
        inputs=[Artifact(name="message", path="message")],
    )

    with Steps(name="artifact-example"):
        producer = Step(name="generate-artifact", template=hello_world_to_file)
        Step(
            name="consume-artifact",
            template=print_message_from_file,
            arguments={"message": producer.get_artifact("hello-art")},
        )
