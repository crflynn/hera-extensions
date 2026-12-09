# Keep recipes alphabetized.
# Build the documentation site.
docs: sync
    uv run --group dev zensical build --strict

# Serve documentation with live reload.
docs-serve: sync
    uv run --group dev zensical serve
