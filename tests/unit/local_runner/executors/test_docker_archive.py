import io
import os
import tarfile

import pytest

from hera_extensions.local_runner._workspace import WorkspaceError
from hera_extensions.local_runner.executors import _docker_archive


def _archive(header: tarfile.TarInfo, payload: bytes = b"") -> io.BytesIO:
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        header.size = len(payload)
        archive.addfile(header, io.BytesIO(payload))
    stream.seek(0)
    return stream


@pytest.mark.parametrize("name", ["result", "long-" + "é" * 100])
def test_download_accepts_one_bounded_regular_file_and_charges_its_size(tmp_path, name):
    stream = _archive(tarfile.TarInfo(name), b"result data")
    destination = tmp_path / "snapshot"
    sizes = []

    _docker_archive.read_file(stream.read, name, destination, sizes.append)

    assert sizes == [11]
    assert destination.read_bytes() == b"result data"


def test_download_charges_before_reading_payload_or_creating_destination(tmp_path):
    stream = _archive(tarfile.TarInfo("result"), b"result data")
    destination = tmp_path / "snapshot"

    def reject(size: int) -> None:
        assert size == 11
        raise WorkspaceError("quota exceeded")

    with pytest.raises(WorkspaceError, match="quota exceeded"):
        _docker_archive.read_file(stream.read, "result", destination, reject)

    assert stream.tell() == tarfile.BLOCKSIZE
    assert not destination.exists()


@pytest.mark.parametrize("entry_type", [tarfile.LNKTYPE, tarfile.SYMTYPE, tarfile.DIRTYPE, tarfile.FIFOTYPE])
def test_download_rejects_nonregular_archive_entries(tmp_path, entry_type):
    header = tarfile.TarInfo("result")
    header.type = entry_type
    stream = _archive(header)
    destination = tmp_path / "snapshot"
    sizes = []

    with pytest.raises(ValueError, match="exactly one regular file"):
        _docker_archive.read_file(stream.read, "result", destination, sizes.append)

    assert sizes == []
    assert not destination.exists()


def test_download_rejects_sparse_metadata(tmp_path):
    header = tarfile.TarInfo("result")
    header.pax_headers = {"GNU.sparse.map": "0,1"}
    stream = _archive(header, b"a")
    destination = tmp_path / "snapshot"
    sizes = []

    with pytest.raises(ValueError, match="unsupported .* PAX metadata"):
        _docker_archive.read_file(stream.read, "result", destination, sizes.append)

    assert sizes == []
    assert not destination.exists()


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX file ownership and symlinks")
def test_upload_archives_exact_basename_as_task_user_without_following_symlinks(tmp_path):
    source = tmp_path / "snapshot"
    source.write_bytes(b"input")
    link = tmp_path / "link"
    link.symlink_to(source)
    stream = io.BytesIO()

    def write(data: bytes) -> None:
        stream.write(data)

    with pytest.raises(OSError):
        _docker_archive.write_file(write, link, "input.txt")
    assert stream.tell() == 0

    _docker_archive.write_file(write, source, "input.txt")
    stream.seek(0)
    with tarfile.open(fileobj=stream) as archive:
        (entry,) = archive.getmembers()
        assert entry.isreg() and entry.name == "input.txt"
        assert (entry.uid, entry.gid, entry.mode) == (os.getuid(), os.getgid(), 0o600)
        payload = archive.extractfile(entry)
        assert payload is not None and payload.read() == b"input"
