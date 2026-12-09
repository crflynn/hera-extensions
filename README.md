# Hera Extensions

Five extensions for [Hera](https://github.com/argoproj-labs/hera) workflows:

- `hera_extensions.local_runner` runs supported workflows with host Python and opt-in Docker containers.
- `hera_extensions.validation` checks Argo workflows and common Kubernetes metadata offline.
- `hera_extensions.helm` prepares Hera workflows for Helm rendering.
- `hera_extensions.schedules` provides reusable cron values and validation.
- `hera_extensions.template_tags` provides string-compatible Argo Workflow variable tags.

## Run a workflow locally

```python
from hera_extensions.local_runner import run

result = run(workflow)  # a hera.workflows.Workflow
print(result.phase)
```

The project is alpha.
See the [documentation site](https://crflynn.github.io/hera-extensions/) for guides and API references.

## Requirements

- [mise](https://mise.jdx.dev/) to install the project tools
- [just](https://just.systems/) commands are available after `mise install`

## Getting started

```sh
# Bootstrap mise-managed just, then run the complete project setup.
mise install
just setup
just test
```

## Documentation

```sh
just docs-serve
```

Open the local URL printed by Zensical. The documentation source is in `docs/`.

## Development commands

- `just setup` — install mise-managed tools and initialize the environment
- `just lint` — check code style and common errors with Ruff
- `just format` — format Python source with Ruff, Markdown with mdformat, and YAML with yamlfmt
- `just format-check` — check Python, Markdown, and YAML formatting without modifying files
- `just typecheck` — check types with ty
- `just test` — run the unit and integration test suites
- `just test-unit` — run unit tests, which do not execute workflow task code
- `just test-integration` — run integration tests, which execute workflow tasks in real processes
- `just test-docker` — run the Docker integration tests against a local Linux Docker daemon
- `just test-compat [resolution] [python]` — run both test suites with the lowest (`lowest-direct`) or highest (`highest`) dependency versions that `pyproject.toml` allows, ignoring `uv.lock`
- `just docs` — build the documentation
- `just build` — build the Python distribution
- `just check` — run lint, formatting, type checks, tests, docs, and build

GitHub Actions has separate test and format workflows.
Both use the project's existing just recipes.
The `test-docker` job runs the live Docker cases separately from the regular integration run.
The test workflow also runs `just test-compat` for each supported Python version with the lowest and the highest allowed dependencies.

Tool settings live in dedicated files: `ruff.toml`, `ty.toml`, `pytest.ini`, `.mdformat.toml`, and `.yamlfmt`.
just recipes are grouped into `justfiles/project.just`, `test.just`, `format.just`, and `docs.just`, then imported by the root `justfile`.
Package metadata and development dependencies are in `pyproject.toml`.

## Logging settings

`hera_extensions.logging` exposes `LoggingSettings` and a package-level `settings` instance.
The settings read `LOG_*` variables from the environment and the project `.env` file.

```python
from hera_extensions.logging import settings

settings.level
settings.format
```

## Logging

The generated package exposes one project logger and an opt-in logging configuration:

```python
from hera_extensions.logging import configure_logging
from hera_extensions.logging import logger

configure_logging()
logger.info("Application started")
```

Call `configure_logging()` from an application entry point; importing the library does not configure the root logger.
It uses `settings.level` and `settings.format` unless you pass an explicit numeric level.

## Releases and repository automation

Pull request commits must use Conventional Commit headers, such as `feat: add a feature` or `fix: correct a bug`.
Release Please opens a release pull request from the default branch and updates `CHANGELOG.md`, the version in `pyproject.toml`, and the matching project version in `uv.lock`.
Merging that pull request creates a GitHub Release, builds the wheel and source distribution from the release commit, and publishes both to PyPI.
Set the `RELEASE_PLEASE_TOKEN` repository Actions secret to a GitHub token scoped to this repository with `Contents`, `Issues`, and `Pull requests` write access.
This token is for Release Please, not PyPI.

Before merging the first release pull request:

1. In GitHub **Settings → Environments**, configure the `release` environment to allow deployments only from the default branch (`main`).
1. In [PyPI Publishing](https://pypi.org/manage/account/publishing/), add a [pending Trusted Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) with project `hera-extensions`, owner `crflynn`, repository `hera-extensions`, workflow filename `release-please.yml`, and environment `release`.
   If the project already exists and you own it, add the publisher from that project's Publishing page instead.

PyPI Trusted Publishing uses short-lived credentials supplied by GitHub Actions, so no PyPI API token is needed.
If the build or PyPI upload fails after GitHub creates the release, correct the cause and rerun the failed jobs from the original workflow run.

`.github/repository-settings.yml` sets squash commits to use the pull request title and description, defines default-branch protection, and manages repository labels.
The `apply-settings` workflow previews settings changes on pull requests and applies the trusted default-branch version after a push.
Set the `REPOSITORY_SETTINGS_TOKEN` Actions secret to a token with `Administration: write` and `Issues: write`.
The preview fetches only the settings file at the pull request's head commit and reads it in dry-run mode without checking out or executing pull request code.
The default-branch ruleset requires the `test-docker` job in addition to the regular test and formatting checks.

The Renovate configuration checks for updates on weekends and automerges minor and patch updates after required checks pass.
Install the Renovate GitHub App to enable dependency updates.
The stale workflow marks inactive pull requests after 60 days, closes them and deletes their source branches after a further 60 inactive days, and deletes eligible branches after 120 days.
Manual stale-workflow runs use dry-run mode.
