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
| `runner` | `run()` and `validate()`, workflow arguments, task preparation, and scheduling |
| `spec` | Loading the manifest, checking it against the accepted fields, and building the plan |
| `_fanout` | Shared parsing and item expansion for `withItems`, `withParam`, and `withSequence` |
| `_attempts` | Executor calls, retries, deadlines, and script results for a prepared task |
| `templating` | The supported `{{...}}` references and their substitution |
| `executors.base` | The `Executor` protocol, `ProcessOutcome`, and `write_script()` |
| `executors.process` | `SubprocessExecutor` |
| `executors.in_process` | `InProcessExecutor` |
| `results` | `WorkflowResult`, `TaskResult`, and `Phase` |
| `exceptions` | `Issue` and the exception classes |
| `hera_extensions.logging` | Logging settings, logger, and setup |

Data models are frozen pydantic models, as in Hera.

## Tests

The tests are in two suites:

- `tests/unit/` does not run workflow task code.
  It checks templating, the spec checks, results, and the scheduler with a fake executor.
  Run it with `just test-unit`.
- `tests/integration/` runs workflows with the real executors and renders Helm chart templates with the Helm CLI.
  Run it with `just test-integration`.
  `mise install` installs the Helm version pinned in `mise.toml`.

Test directories group cases by extension: `local_runner`, `validation`, and `helm`.
For example, the tests for `src/hera_extensions/local_runner/executors/base.py` are in `tests/unit/local_runner/executors/test_base.py`.
Pytest uses `--import-mode=importlib`, so test files in different directories can have the same name.

### Docker integration

Run `just test-docker` with a local Linux Docker daemon to exercise the live cases in `tests/integration/local_runner/test_docker.py`.
The tests may pull the BusyBox image if it is missing.
The regular integration run leaves the live cases off by default; the dedicated `test-docker` job enables them on a GitHub-hosted Linux runner.

### Dependency versions

`uv.lock` pins one version of each dependency, and `just test` uses those versions.
`just test-compat` runs both suites against the ends of the ranges in `pyproject.toml` instead:

```sh
just test-compat lowest-direct 3.12  # the lowest allowed Hera, pydantic, and other direct dependencies
just test-compat highest 3.14        # the newest allowed versions, such as a new Hera 7.x release
```

It ignores `uv.lock`, installs into a temporary environment that it deletes afterward, and installs only wheels.
Without a wheel for a version on a Python, it uses the lowest version that has one, so the lowest versions can differ by Python.
CI runs it for Python 3.12, 3.13, and 3.14 with both resolutions.
When you change a lower bound in `pyproject.toml`, run `just test-compat lowest-direct`.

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

The [Extensions overview](../extensions/index.md) links to each extension's API pages, which use mkdocstrings to render docstrings.
Write Google-style docstrings, and document model fields with a docstring on the line after the field.
A public function or method without a docstring does not appear in the reference.
Link to an API object with a relative link to its page and its full path as the anchor, for example `` [`Executor`](../extensions/local-runner/api/executors.md#hera_extensions.local_runner.executors.Executor) ``.
Do not use the autorefs `[text][identifier]` form, because mdformat escapes its brackets and the link disappears without a build error.

## Design documents

- The [local runner PRD](../design/local-runner-prd.md) defines its product scope and feature phases.
- The [Phase 0 notes](../design/phase-0.md) record findings and decisions from the first spike.
- The [Phase 1 notes](../design/phase-1.md) record decisions for Phase 1 features, such as nested templates.
