# Phase 0 notes

This page records spike findings for the Phase 0 contract in the [local runner PRD](local-runner-prd.md).
It is a working log, not a compatibility commitment.

## Hera 7.2.0 object model

A Hera `Workflow` object keeps the Python callable for each `@script()` template.
`Script.source` is the decorated function, and `Script.constructor` is an `InlineScriptConstructor` by default.

For an inline script, Hera generates a standalone Python program from the function body.
That program is what Argo runs: it parses each input with `json.loads` and falls back to the raw string, and its stdout becomes `outputs.result`.
Running the generated program, rather than calling the function, reproduces those semantics.
It also means the runner works from the serialized Argo manifest, so a YAML input is possible later.

An inline script that returns a value compiles to a top-level `return`, which is a `SyntaxError`.
Such a task also fails in Argo.

A script that uses Hera's runner constructor (`@script(constructor="runner")`) has no generated program.
Its manifest sets `script.args` to `["-m", "hera.workflows.runner", "-e", "<module>:<function>"]` and `script.source` to `{{inputs.parameters}}`.
Argo writes the input parameters as a JSON list to a file and passes the file path to Hera's runner module.
The runner module imports the function, parses each input with the function's type annotations, calls it, and prints the return value:
strings as-is, other values as JSON, and nothing for a falsy value.
An annotated output (`Annotated[..., Parameter(...)]`) adds `outputs.parameters` and a `hera__outputs_directory` environment variable.

DAG tasks keep the referenced template object in `Task.template` and the dependency expression in `Task.depends`, for example `"t1"`.
Task arguments hold Argo variable strings, for example `{"x": "{{tasks.t1.outputs.result}}"}`.
Phase 1 therefore needs a small, defined substitution subset, even before Phase 2 expressions.

## Phase 0 decisions

- Accept a Hera `Workflow` object, or the Argo manifest that Hera builds from it.
  The runner checks and runs the manifest, and runs each script's generated source with host Python.
- Support inline Script templates and Hera runner-constructor scripts in Phase 1.
  Reject other constructors and any other `script.args` until each one has a contract.
- Reject an inline script that returns a value before any task runs, with a hint to print the result or use the runner constructor.
- Parse `depends` as a restricted grammar (task names joined by `&&`) and reject `||`, `!`, and `.Succeeded`-style qualifiers until Phase 2.
- Pin the supported range to Hera `>=7.2.0,<8`.

## Decision: task execution model

Decided 2026-12-06.

- The default executor runs each task in its own subprocess.
  A subprocess can be terminated on cancellation or timeout, which a thread cannot.
  It also gives each task a separate environment, working directory, and captured stdout, which is closer to an Argo pod.
- The scheduler runs in the parent process and only waits on tasks, so it uses threads or asyncio and does not need parallel Python execution.
- An optional in-process executor runs tasks one at a time for fast, deterministic tests and debugger use.
  It does not support cancellation or parallelism, and the documentation must say so.
- The minimum Python version stays 3.12.
  The design does not depend on free-threaded builds (3.13t, 3.14t) or subinterpreters.
- Task arguments and results cross the process boundary as serialized values, consistent with Argo parameter passing.

## Decision: `outputs.result` text

Decided 2026-12-06.

Argo's `WorkflowExecutor.CaptureScriptResult` (`workflow/executor/executor.go`) removes exactly one trailing `\n` from stdout.
It does not remove other whitespace or a `\r`.
It then keeps only the last 256 kB and logs a warning.
The runner does the same.

## Decision: runner-constructor scripts

Decided 2026-12-06.

- Support runner-constructor scripts for parameter inputs and return values in Phase 1.
  They are common in current Hera code, and their result semantics are those of Hera's runner module.
- Run Hera's own runner module rather than calling the function, so parsing and printing stay identical to Argo.
  For each task, the runner writes a short launcher program that writes `inputs.json` and runs `hera.workflows.runner` with `runpy`.
  Both executors run the launcher like any other script, so the `Executor` protocol does not change.
- The task imports the function's module from the host environment.
  If the module is loaded in the calling process, the runner adds the directory it was imported from to the task's import path.
- Reject annotated outputs until output parameters exist in Phase 3.
  The `outputs` and `script.env` fields that Hera writes for them are already outside the accepted fields.

## Open questions

None.

## Phase 0 closeout

Phase 0 is complete for the local-runner contract and execution model.

- **Hera/Python range:** Python 3.12 or newer; Hera `>=7.2.0,<8`, as declared in `pyproject.toml`.
- **Input:** a Hera `Workflow` object or its Argo Workflow manifest mapping.
- **Script execution:** Hera's inline Script constructor and runner constructor. Other script forms and non-Script templates are rejected before task execution.
- **Execution model:** subprocess per task by default, with bounded scheduling; an opt-in serial in-process executor for debugging and tests.
- **Feature boundary:** the [supported-features guide](../extensions/local-runner/guides/supported-features.md) defines accepted fields, dependencies, result substitutions, and unsupported features.
- **Evidence in the repository:** unit tests cover rejection before task execution and scheduler behavior; integration tests cover local execution, both executors, task failures, and no network connections.

This closes the Phase 0 exit criteria in the PRD: the input and Script contract is documented, a minimal workflow can execute locally, unsupported constructs are checked before task execution, and the initial feature boundary is published.

This is not an Argo-version conformance claim. The initial local runner does not select an Argo release as a compatibility target or claim equivalence with Argo. Version-specific Argo validation is a separate, still-open decision in the offline validation design.

Package-name availability and ownership, user-validated workflows, and numeric success targets remain product-level discovery work; they do not block this Phase 0 contract closeout. Argo-version conformance is outside the initial local-runner scope.
