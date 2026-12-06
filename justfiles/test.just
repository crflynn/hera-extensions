# Run the test suite.
test: sync
    uv run --group dev pytest

# Check code style and common errors.
lint: sync
    uv run --group dev ruff check .

# Check Python types.
typecheck: sync
    uv run --group dev ty check

# Run every local quality check and build.
check: lint format-check typecheck test docs build
