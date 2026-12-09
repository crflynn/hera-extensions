# Keep recipes alphabetized.
# Format Python, Markdown, and YAML files.
format: sync
    uv run --group dev ruff format .
    uv run --group dev mdformat README.md docs
    yamlfmt .

# Verify Python, Markdown, and YAML formatting without modifying files.
format-check: sync
    uv run --group dev ruff format --check .
    uv run --group dev mdformat --check README.md docs
    yamlfmt -lint .
