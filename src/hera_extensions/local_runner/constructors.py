"""Build the program that runs a Script template made by Hera's runner constructor.

In Argo, a runner-constructor script runs `python -m hera.workflows.runner -e <module>:<function> <file>`,
where `<file>` holds the template's `{{inputs.parameters}}` as a JSON list.
Hera's runner imports the function, parses the inputs, calls the function, and prints the return value.

The runner reproduces this with a short launcher program instead of a different command line,
so every executor can run it like an inline script.
The launcher writes `inputs.json` in the task directory and runs Hera's runner module from the host environment.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path

RUNNER_MODULE = "hera.workflows.runner"
RUNNER_SOURCE = "{{inputs.parameters}}"
INPUTS_FILE = "inputs.json"
ENTRYPOINT = re.compile(r"[A-Za-z_][\w.]*:[A-Za-z_]\w*")


def runner_entrypoint(args: object) -> str | None:
    """Return `<module>:<function>` if `args` is exactly what Hera's runner constructor writes, else `None`."""
    if not isinstance(args, list) or len(args) != 4:
        return None
    if args[:3] != ["-m", RUNNER_MODULE, "-e"]:
        return None
    entrypoint = args[3]
    return entrypoint if isinstance(entrypoint, str) and ENTRYPOINT.fullmatch(entrypoint) else None


def import_root(module: str) -> Path | None:
    """Return the `sys.path` directory that `module` was imported from in this process, if it is loaded.

    Workflows built in this process have their task modules loaded, but a task process starts in its own
    directory and may not find them; the runner adds this directory to the task's import path.
    """
    loaded = sys.modules.get(module)
    file = getattr(loaded, "__file__", None)
    if not file:
        return None
    path = Path(file).resolve()
    if path.name == "__init__.py":
        path = path.parent
    else:
        path = path.with_suffix("")
    parts = module.split(".")
    if len(path.parts) <= len(parts) or list(path.parts[-len(parts) :]) != parts:
        return None
    return path.parents[len(parts) - 1]


def runner_source(entrypoint: str, inputs: Mapping[str, str]) -> str:
    """Return a program that runs Hera's runner for `entrypoint` with `inputs` as the template's input values."""
    module = entrypoint.split(":", 1)[0]
    root = import_root(module)
    parameters = [{"name": name, "value": value} for name, value in inputs.items()]
    lines = [
        "import pathlib",
        "import runpy",
        "import sys",
        "",
        f"pathlib.Path({INPUTS_FILE!r}).write_text({json.dumps(parameters)!r}, encoding='utf-8')",
    ]
    if root is not None:
        lines.append(f"sys.path.insert(0, {str(root)!r})")
    lines += [
        f"sys.argv = [{RUNNER_MODULE!r}, '-e', {entrypoint!r}, {INPUTS_FILE!r}]",
        f"runpy.run_module({RUNNER_MODULE!r}, run_name='__main__', alter_sys=True)",
        "",
    ]
    return "\n".join(lines)
