"""Failure recovery for local artifact staging and materialization."""

from concurrent.futures import CancelledError

import pytest

from hera_extensions.local_runner import ArtifactLimits
from hera_extensions.local_runner._workspace import WorkspaceError
from hera_extensions.local_runner._workspace import open_workspace
from hera_extensions.local_runner.spec import ArtifactSpec


@pytest.mark.parametrize("cancel_during", ["publish", "materialize"])
def test_cancelled_copy_leaves_no_artifact_and_releases_budget(cancel_during, tmp_path):
    limits = ArtifactLimits(max_artifacts=2, max_artifact_bytes=32, max_total_bytes=64)
    artifact = ArtifactSpec(name="report", path="data")

    def proceed():
        pass

    checkpoints = 0

    def cancel():
        nonlocal checkpoints
        checkpoints += 1
        if checkpoints == 10:
            raise CancelledError

    with open_workspace(tmp_path, "main", limits) as workspace:
        producer = workspace.root / "producer"
        consumer = workspace.root / "consumer"
        source = producer / "data"
        source.mkdir(parents=True)
        for index in range(32):
            (source / str(index)).write_bytes(b"a")
        bindings = ((artifact, producer, artifact.name),)

        if cancel_during == "publish":
            with pytest.raises(CancelledError):
                workspace.publish(producer, (artifact,), cancel)
            with pytest.raises(WorkspaceError):
                workspace.materialize(consumer, bindings, proceed)
        workspace.publish(producer, (artifact,), proceed)

        if cancel_during == "materialize":
            with pytest.raises(CancelledError):
                workspace.materialize(consumer, bindings, cancel)
            assert not (consumer / "data").exists()
        workspace.materialize(consumer, bindings, proceed)
        assert sorted((path.name, path.read_bytes()) for path in (consumer / "data").iterdir()) == sorted(
            (str(index), b"a") for index in range(32)
        )


def test_cancellation_removes_temporary_workspace():
    with pytest.raises(CancelledError), open_workspace(None, "main", None) as workspace:
        root = workspace.root
        (root / "task-script.py").touch()
        raise CancelledError

    assert not root.exists()
