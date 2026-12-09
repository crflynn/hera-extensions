# Keep recipes alphabetized.
# Run every local quality check and build.
check: lint format-check typecheck test docs build

# Check code style and common errors.
lint: sync
    uv run --group dev ruff check .

# Run the unit and integration test suites.
test: test-unit test-integration

# Run all tests with the lowest-direct or highest dependency versions that pyproject.toml allows.
test-compat resolution="highest" python="3.12":
    #!/usr/bin/env bash
    set -euo pipefail
    # A temporary environment outside the project, so it is never packaged and never replaces .venv.
    env_dir="$(mktemp -d)"
    trap 'rm -rf "$env_dir"' EXIT
    uv venv --quiet --python {{ python }} "$env_dir"
    uv pip install --python "$env_dir" --resolution {{ resolution }} --only-binary :all: --editable . --group dev
    "$env_dir/bin/python" -m pytest tests

# Run the live integration cases against a local Linux Docker daemon.
test-docker: sync
    HERA_EXTENSIONS_TEST_DOCKER=1 uv run --group dev pytest \
        tests/integration/local_runner/test_docker.py \
        tests/integration/local_runner/test_graph_output_parameters.py::test_nested_graph_can_forward_named_container_outputs

# Run integration tests, which execute workflow tasks in real processes.
test-integration: sync
    uv run --group dev pytest tests/integration

# Run unit tests, which do not execute workflow task code.
test-unit: sync
    uv run --group dev pytest tests/unit

# Check Python types.
typecheck: sync
    uv run --group dev ty check
