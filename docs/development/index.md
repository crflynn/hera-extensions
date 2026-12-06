# Development

## Set up

Install [mise](https://mise.jdx.dev/), then run:

```sh
mise install
just setup
```

`just check` runs lint, format checks, type checks, both test suites, the docs build, and the package build.
The README lists every `just` command.

## Source layout

| Module | Responsibility |
| --- | --- |
| `runner` | `run()` and `validate()`, workflow arguments, and the scheduler |
| `spec` | Loading the manifest, checking it against the accepted fields, and building the plan |
| `templating` | The supported `{{...}}` references and their substitution |
| `executors.base` | The `Executor` protocol, `ProcessOutcome`, and `write_script()` |
| `executors.process` | `SubprocessExecutor` |
| `executors.in_process` | `InProcessExecutor` |
| `results` | `WorkflowResult`, `TaskResult`, and `Phase` |
| `exceptions` | `Issue` and the exception classes |
| `config`, `logging` | Settings and logging setup from the project template |

Data models are frozen pydantic models, as in Hera.

## Tests

The tests are in two suites:

- `tests/unit/` does not run workflow task code.
  It checks templating, the spec checks, results, and the scheduler with a fake executor.
  Run it with `just test-unit`.
- `tests/integration/` runs workflows with the real executors.
  Run it with `just test-integration`.

Unit test modules follow the source layout.
For example, the tests for `src/hera_local_runner/executors/base.py` are in `tests/unit/executors/test_base.py`.
Pytest uses `--import-mode=importlib`, so test files in different directories can have the same name.

## Fixture workflows

`tests/fixtures/workflows/` holds one module per Hera feature.
Each module defines `workflow` and states in its docstring what the tests expect from it.
Module names describe the feature, for example `dag_fan_in.py` or `unsupported_when.py`.
Shared inline scripts are in `tests/fixtures/scripts.py`.

To test a new feature:

1. Add a module named after the feature to `tests/fixtures/workflows/`.
1. Add it to `SUPPORTED` or `UNSUPPORTED` in `tests/fixtures/workflows/__init__.py`.
   A unit test fails if a module is in neither list, and every module is checked against its list.
1. Add unit tests for the plan or the issues, and integration tests for the run.

Hera reads inline script source with `inspect`, so define scripts in a module, not in a test function.
A script body runs as a standalone program and must import what it uses.

The type checker does not understand Hera's decorator and `>>` types, so `ty.toml` turns off two rules for `tests/fixtures/`.

## Documentation

The docs in `docs/` are built with Zensical.
Run `just docs-serve` to preview them with live reload, and `just docs` to build them in strict mode.
The preview reloads the open page when a file in `docs/`, `zensical.toml`, or a docstring in `src/` changes.

The [API reference](../api/index.md) is generated from docstrings by mkdocstrings, which Zensical supports directly.
Write Google-style docstrings, and document model fields with a docstring on the line after the field.
A public function or method without a docstring does not appear in the reference.
Link to an API object with a relative link to its page and its full path as the anchor, for example `` [`Executor`](../api/executors.md#hera_local_runner.executors.Executor) ``.
Do not use the autorefs `[text][identifier]` form, because mdformat escapes its brackets and the link disappears without a build error.

## Design documents

- The [PRD](../design/prd.md) defines the product scope and feature phases.
- The [Phase 0 notes](../design/phase-0.md) record findings and decisions from the first spike.
- The [Phase 1 notes](../design/phase-1.md) record decisions for Phase 1 features, such as nested templates.
