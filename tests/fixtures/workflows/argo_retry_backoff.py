"""Script retry backoff adapted from Argo's retry-backoff and Hera's retry_script examples.

Sources:
- https://github.com/argoproj/argo-workflows/blob/main/examples/retry-backoff.yaml
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/upstream/retry_script.py
"""

from hera.workflows import RetryStrategy
from hera.workflows import Workflow
from hera.workflows import script
from hera.workflows.models import Backoff


@script(
    retry_strategy=RetryStrategy(
        retry_policy="Always",
        limit="2",
        backoff=Backoff(duration="1ms", factor="2", max_duration="10m", cap="1500us"),
    )
)
def retry_script():
    import sys

    print("failed")
    sys.exit(1)


with Workflow(generate_name="argo-retry-backoff-", entrypoint="retry-script") as workflow:
    retry_script()
