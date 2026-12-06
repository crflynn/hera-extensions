"""Inline Hera scripts shared by the fixture workflows.

Hera reads inline script source with `inspect`, so scripts must live in a real module.
Each body runs as a standalone program, so it imports what it uses.
"""

from hera.workflows import script


@script()
def add(a: int, b: int = 1):
    """Print `a + b`, which becomes the task's `outputs.result`."""
    print(a + b)


@script()
def join(left: str, right: str):
    """Print `left+right`."""
    print(f"{left}+{right}")


@script()
def fail(message: str = "boom"):
    """Print `message` to stderr and exit with code 3."""
    import sys

    print(message, file=sys.stderr)
    sys.exit(3)


@script()
def record(name: str, log_dir: str, seconds: float = 0.3):
    """Sleep, then write the start and end times to `log_dir/name` so tests can measure overlap."""
    import pathlib
    import time

    start = time.time()
    time.sleep(seconds)
    pathlib.Path(log_dir, name).write_text(f"{start} {time.time()}")
    print(name)
