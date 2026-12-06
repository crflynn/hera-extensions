# Phase 0 notes

This page records spike findings for the Phase 0 contract in the [PRD](prd.md).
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

DAG tasks keep the referenced template object in `Task.template` and the dependency expression in `Task.depends`, for example `"t1"`.
Task arguments hold Argo variable strings, for example `{"x": "{{tasks.t1.outputs.result}}"}`.
Phase 1 therefore needs a small, defined substitution subset, even before Phase 2 expressions.

## Proposed Phase 0 decisions

- Accept a Hera `Workflow` object, or the Argo manifest that Hera builds from it.
  The runner checks and runs the manifest, and runs each script's generated source with host Python.
- Support only inline Script templates in Phase 1; reject runner-constructor scripts (`script.args`) and other constructors until each one has a contract.
- Reject an inline script that returns a value before any task runs, with a hint to print the result.
- Parse `depends` as a restricted grammar (task names joined by `&&`) and reject `||`, `!`, and `.Succeeded`-style qualifiers until Phase 2.
- Pin the initial supported range to Hera `7.x`.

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

## Open questions

- Whether Argo trims only the trailing newline from `outputs.result` or all surrounding whitespace.
  The runner removes one trailing newline; this needs a conformance check against Argo.
- Whether to support runner-constructor scripts, which return values through Hera's runner module.
