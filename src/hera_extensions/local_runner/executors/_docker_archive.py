"""Stream the single-file tar format used by Docker's Linux archive commands."""

from __future__ import annotations

import os
import stat
import tarfile
from collections.abc import Callable
from pathlib import Path

_BLOCK = tarfile.BLOCKSIZE
_ZERO_BLOCK = bytes(_BLOCK)
_CHUNK_BYTES = 64 * 1024
_MAX_PAX_BYTES = 4096
_PAX_KEYS = {b"path", b"size", b"mtime", b"uid", b"gid", b"SCHILY.xattr.security.capability"}


def _open_nofollow(path: str, flags: int) -> int:
    return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)


def write_file(write: Callable[[bytes], None], source: Path, basename: str) -> None:
    """Write one regular file for extraction into an existing container directory."""
    with open(source, "rb", opener=_open_nofollow) as payload:
        metadata = os.fstat(payload.fileno())
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError(f"not a regular file: {source}")
        header = tarfile.TarInfo(basename)
        header.size = metadata.st_size
        header.mode = 0o600
        header.uid = os.getuid()
        header.gid = os.getgid()
        write(header.tobuf())
        remaining = header.size
        while remaining:
            data = payload.read(min(remaining, _CHUNK_BYTES))
            if not data:
                raise ValueError(f"input file shrank during upload: {source}")
            write(data)
            remaining -= len(data)
        write(bytes(-header.size % _BLOCK) + _ZERO_BLOCK * 2)


def _read_exact(read: Callable[[int], bytes], size: int, *, allow_eof: bool = False) -> bytes:
    data = bytearray()
    while len(data) < size:
        chunk = read(size - len(data))
        if not chunk:
            if allow_eof and not data:
                return b""
            raise ValueError("truncated Docker archive")
        data.extend(chunk)
    return bytes(data)


def _read_header(read: Callable[[int], bytes]) -> tarfile.TarInfo:
    block = _read_exact(read, _BLOCK)
    # Docker emits USTAR/PAX, using no USTAR path prefix for a single basename.
    if block[257:265] != tarfile.POSIX_MAGIC or any(block[345:]):
        raise ValueError("expected a Docker USTAR/PAX archive header")
    try:
        header = tarfile.TarInfo.frombuf(block, "utf-8", "surrogateescape")
    except tarfile.HeaderError as error:
        raise ValueError("invalid Docker archive header") from error
    if header.linkname or header.size < 0:
        raise ValueError("invalid Docker archive link or size")
    return header


def _read_pax(read: Callable[[int], bytes], size: int) -> dict[bytes, bytes]:
    if not 0 < size <= _MAX_PAX_BYTES:
        raise ValueError("invalid Docker PAX metadata size")
    data = _read_exact(read, size)
    if any(_read_exact(read, -size % _BLOCK)):
        raise ValueError("invalid Docker PAX padding")
    records = {}
    offset = 0
    while offset < size:
        separator = data.find(b" ", offset, offset + 5)
        length = data[offset:separator] if separator != -1 else b""
        if not length.isdigit():
            raise ValueError("invalid Docker PAX record length")
        end = offset + int(length)
        if not separator + 3 <= end <= size or data[end - 1] != 10:
            raise ValueError("invalid Docker PAX record framing")
        key, equals, value = data[separator + 1 : end - 1].partition(b"=")
        if not equals or key not in _PAX_KEYS or key in records:
            raise ValueError("unsupported or duplicate Docker PAX metadata")
        records[key] = value
        offset = end
    return records


def read_file(read: Callable[[int], bytes], basename: str, destination: Path, charge: Callable[[int], None]) -> None:
    """Copy the payload of one regular entry without extracting any archive paths."""
    header = _read_header(read)
    pax = {}
    if header.type == tarfile.XHDTYPE:
        pax = _read_pax(read, header.size)
        header = _read_header(read)
    filename = pax[b"path"].decode("utf-8", "surrogateescape") if b"path" in pax else header.name
    if header.type != tarfile.REGTYPE or filename != basename:
        raise ValueError(f"Docker archive must contain exactly one regular file named {basename!r}")
    size = header.size
    if b"size" in pax:
        encoded_size = pax[b"size"]
        if len(encoded_size) > 19 or not encoded_size.isdigit() or (size := int(encoded_size)) >= 1 << 63:
            raise ValueError("invalid Docker PAX file size")
    charge(size)
    with destination.open("xb") as payload:
        remaining = size
        while remaining:
            data = read(min(remaining, _CHUNK_BYTES))
            if not data:
                raise ValueError("truncated Docker archive payload")
            payload.write(data)
            remaining -= len(data)
    if any(_read_exact(read, -size % _BLOCK + 2 * _BLOCK)):
        raise ValueError("unexpected data after Docker archive payload")
    for _ in range(tarfile.RECORDSIZE // _BLOCK):
        block = _read_exact(read, _BLOCK, allow_eof=True)
        if not block:
            return
        if block != _ZERO_BLOCK:
            raise ValueError("unexpected data after Docker archive terminator")
    raise ValueError("excess padding after Docker archive terminator")
