"""Static item-field mapping adapted from pinned Hera examples.

Sources:
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/script_argument_mapping.py
- https://github.com/argoproj-labs/hera/blob/00c3682887864ac02a069dd20e6ad5d7413a7410/examples/workflows/loops/json_payload_fanout.py
"""

from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script


@script()
def test_key_mapping(key_1: str, key_2: str):
    print(f"{key_1}, {key_2}")


@script()
def test_scalar_key_mapping(count: int, active: bool, ratio: float):
    print(f"{count}:{active}:{ratio}")


with Workflow(generate_name="item-field-mapping-", entrypoint="steps") as workflow:
    with Steps(name="steps"):
        test_key_mapping(
            name="test-key-mapping",
            with_items=[
                {"key_1": "value:1-1", "key_2": "value:2-1"},
                {"key_1": "value:1-2", "key_2": "value:2-2"},
                {"key_1": "value:1-3", "key_2": "value:2-3"},
                {"key_1": "value:1-4", "key_2": "value:2-4"},
            ],
        )
        test_scalar_key_mapping(
            name="test-scalar-key-mapping",
            with_items=[
                {"count": 1, "active": True, "ratio": 1.5},
                {"count": 2, "active": False, "ratio": 2.25},
            ],
        )
