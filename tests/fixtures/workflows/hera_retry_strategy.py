"""Script retryStrategy adapted from Hera's pinned upstream example.

Source:
https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/upstream/retry_script.py
"""

from hera.workflows import RetryStrategy
from hera.workflows import Workflow
from hera.workflows import script


@script(retry_strategy=RetryStrategy(limit="1"))
def retry_script():
    import sys

    print("failed")
    sys.exit(1)


with Workflow(generate_name="hera-retry-strategy-", entrypoint="retry-script") as workflow:
    retry_script()
