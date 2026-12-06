# Run the unit and integration test suites.
test: test-unit test-integration

# Run unit tests, which do not execute workflow task code.
test-unit: sync
    uv run --group dev pytest tests/unit

# Run integration tests, which execute workflow tasks in real processes.
test-integration: sync
    uv run --group dev pytest tests/integration

# Check code style and common errors.
lint: sync
    uv run --group dev ruff check .

# Check Python types.
typecheck: sync
    uv run --group dev ty check

# Run every local quality check and build.
check: lint format-check typecheck test docs build
