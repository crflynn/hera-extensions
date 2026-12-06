"""Hera workflows used by the tests.

Hera reads inline script source with `inspect`, so these must live in a real module.
Inline script bodies run as standalone programs, so each one imports what it uses.
"""

from hera.workflows import DAG
from hera.workflows import Container
from hera.workflows import Parallel
from hera.workflows import Steps
from hera.workflows import Workflow
from hera.workflows import script


@script()
def add(a: int, b: int = 1):
    print(a + b)


@script()
def join(left: str, right: str):
    print(f"{left}+{right}")


@script()
def fail(message: str = "boom"):
    import sys

    print(message, file=sys.stderr)
    sys.exit(3)


@script()
def record(name: str, log_dir: str, seconds: float = 0.3):
    import pathlib
    import time

    start = time.time()
    time.sleep(seconds)
    pathlib.Path(log_dir, name).write_text(f"{start} {time.time()}")
    print(name)


@script()
def returns_value(a: int):
    return a


with Workflow(generate_name="linear-", entrypoint="main", arguments={"start": 1}) as linear:
    with DAG(name="main"):
        first = add(name="first", arguments={"a": "{{workflow.parameters.start}}"})
        second = add(name="second", arguments={"a": first.result, "b": 10})
        third = add(name="third", arguments={"a": second.result})
        first >> second >> third


with Workflow(generate_name="diamond-", entrypoint="main") as diamond:
    with DAG(name="main"):
        top = add(name="top", arguments={"a": 1})
        left = add(name="left", arguments={"a": top.result})
        right = add(name="right", arguments={"a": top.result, "b": 2})
        bottom = join(name="bottom", arguments={"left": left.result, "right": right.result})
        top >> [left, right] >> bottom


with Workflow(generate_name="parallel-", entrypoint="main", arguments={"log_dir": ""}) as parallel:
    with DAG(name="main"):
        for name in ("p1", "p2", "p3", "p4"):
            record(name=name, arguments={"name": name, "log_dir": "{{workflow.parameters.log_dir}}"})


with Workflow(generate_name="failing-", entrypoint="main") as failing:
    with DAG(name="main"):
        ok = add(name="ok", arguments={"a": 1})
        broken = fail(name="broken")
        after = add(name="after", arguments={"a": 1})
        ok >> broken >> after


with Workflow(generate_name="steps-", entrypoint="main") as steps:
    with Steps(name="main"):
        one = add(name="one", arguments={"a": 1})
        with Parallel():
            add(name="two", arguments={"a": one.result})
            add(name="three", arguments={"a": one.result, "b": 2})


with Workflow(generate_name="steps-failing-", entrypoint="main") as steps_failing:
    with Steps(name="main"):
        with Parallel():
            fail(name="bad")
            add(name="sibling", arguments={"a": 1})
        add(name="later", arguments={"a": 1})


with Workflow(generate_name="script-entry-", entrypoint="add", arguments={"a": 41}) as script_entry:
    add()


with Workflow(generate_name="unsupported-", entrypoint="main") as unsupported:
    container = Container(name="echo", image="alpine", command=["echo", "hi"])
    with DAG(name="main"):
        add(name="looped", arguments={"a": "{{item}}"}, with_items=[1, 2])
        add(name="conditional", arguments={"a": 1}, when="{{workflow.name}} == x")
        container(name="in-container")


with Workflow(generate_name="returns-", entrypoint="main") as returns:
    with DAG(name="main"):
        returns_value(name="r", arguments={"a": 1})
