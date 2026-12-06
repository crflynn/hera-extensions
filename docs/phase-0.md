# Phase 0 notes

This page records spike findings for the Phase 0 contract in the [PRD](prd.md).
It is a working log, not a compatibility commitment.

## Hera 7.2.0 object model

A Hera `Workflow` object keeps the Python callable for each `@script()` template.
`Script.source` is the decorated function, and `Script.constructor` is an `InlineScriptConstructor` by default.
A runner that accepts a live `Workflow` object can call the function directly, without source introspection or generated Argo YAML.

A serialized Argo spec holds only generated source text.
A runner that accepts only a serialized spec would need to execute that text, which is a different contract.

DAG tasks keep the referenced template object in `Task.template` and the dependency expression in `Task.depends`, for example `"t1"`.
Task arguments hold Argo variable strings, for example `{"x": "{{tasks.t1.outputs.result}}"}`.
Phase 1 therefore needs a small, defined interpolation subset for `tasks.<name>.outputs.result` and `tasks.<name>.outputs.parameters.<name>`, even before Phase 2 expressions.

## Proposed Phase 0 decisions

- Accept a Hera `Workflow` object as the primary input; defer serialized specs and source entrypoints.
- Support only `InlineScriptConstructor` Script templates in Phase 1; reject `RunnerScriptConstructor` and other constructors until each one has a contract.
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

- How to represent the result of a function that returns a value versus one that prints to stdout, which Argo treats as `outputs.result`.
