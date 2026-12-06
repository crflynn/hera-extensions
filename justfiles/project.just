# Install mise-managed tools and initialize the project environment.
setup:
    mise install
    mise exec -- just sync

# Install the project and all development dependencies.
sync:
    uv sync --all-groups

# Build the source and wheel distributions.
build: sync
    uv build
