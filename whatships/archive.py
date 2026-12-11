"""Read every file in a release, whatever it is packed in, without running anything.

A release can be a directory, an Electron ASAR, a zip (also .apk, .jar,
.whl, .vsix, .crx, .xpi), a tarball, or a Debian package. Archives found
inside the release are opened too, up to a fixed depth, because that is
where an Electron app's code usually is: a .deb holding an app.asar.

Every file comes out as (path, bytes). Nested paths are joined with "!/":
superProductivity.deb!/opt/app/resources/app.asar!/package.json
"""

from __future__ import annotations

import io
import json
import struct
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

MAX_DEPTH = 3
MAX_FILE_BYTES = 256 * 1024 * 1024    # larger members are listed but not read
ZIP_SUFFIXES = (".zip", ".apk", ".aab", ".jar", ".war", ".whl", ".vsix", ".crx", ".xpi", ".ipa", ".nupkg")
TAR_SUFFIXES = (".tar", ".tar.gz", ".tgz", ".tar.xz", ".txz", ".tar.bz2", ".tbz2")


class ArchiveError(RuntimeError):
    """The release cannot be read."""


@dataclass(frozen=True)
class Member:
    path: str             # display path, nested archives joined with "!/"
    data: bytes | None    # None when the member was too large to read
    size: int


def kind_of(name: str, head: bytes) -> str | None:
    lower = name.lower()
    if lower.endswith(".asar"):
        return "asar"
    if lower.endswith(".deb") or head.startswith(b"!<arch>\n"):
        return "deb"
    if lower.endswith(ZIP_SUFFIXES):
        return "zip"
    if lower.endswith(TAR_SUFFIXES):
        return "tar"
    return None


def _asar_members(blob: bytes, prefix: str) -> Iterator[tuple[str, bytes | None, int]]:
    # A Chromium pickle holding the JSON header, then the file bodies.
    if len(blob) < 16:
        raise ArchiveError(f"{prefix} is too short to be an ASAR archive")
    _, header_size, _, json_size = struct.unpack("<4I", blob[:16])
    try:
        header = json.loads(blob[16:16 + json_size].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ArchiveError(f"{prefix} has an unreadable ASAR header") from exc
    base = 8 + header_size

    def walk(node: dict, path: str):
        for name, entry in node.get("files", {}).items():
            here = f"{path}{name}"
            if ".." in Path(here).parts:
                continue
            if "files" in entry:
                yield from walk(entry, here + "/")
            elif entry.get("unpacked") or "link" in entry:
                yield here, None, int(entry.get("size", 0))   # lives beside the archive
            else:
                start = base + int(entry["offset"])
                size = int(entry["size"])
                yield here, blob[start:start + size], size

    yield from walk(header, "")


def _deb_members(blob: bytes) -> Iterator[tuple[str, bytes | None, int]]:
    pos = 8
    while pos + 60 <= len(blob):
        header = blob[pos:pos + 60]
        name = header[:16].decode("ascii", "replace").strip().rstrip("/")
        size = int(header[48:58].decode("ascii").strip())
        body = blob[pos + 60:pos + 60 + size]
        pos += 60 + size + (size % 2)
        if name.startswith(("data.tar", "control.tar")):
            yield from (( f"{name}!/{p}", d, s) for p, d, s in _tar_members(body))
        else:
            yield name, body, size


def _tar_members(blob: bytes) -> Iterator[tuple[str, bytes | None, int]]:
    try:
        with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
            for m in tar.getmembers():
                if not m.isfile():
                    continue
                if m.size > MAX_FILE_BYTES:
                    yield m.name, None, m.size
                    continue
                handle = tar.extractfile(m)
                yield m.name, handle.read() if handle else None, m.size
    except tarfile.TarError as exc:
        raise ArchiveError(f"unreadable tar archive: {exc}") from exc


def _zip_members(blob: bytes) -> Iterator[tuple[str, bytes | None, int]]:
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                if info.file_size > MAX_FILE_BYTES:
                    yield info.filename, None, info.file_size
                    continue
                yield info.filename, z.read(info), info.file_size
    except zipfile.BadZipFile as exc:
        raise ArchiveError(f"unreadable zip archive: {exc}") from exc


_OPENERS = {"asar": lambda blob, prefix: _asar_members(blob, prefix),
            "deb": lambda blob, prefix: _deb_members(blob),
            "zip": lambda blob, prefix: _zip_members(blob),
            "tar": lambda blob, prefix: _tar_members(blob)}


def _expand(path: str, data: bytes | None, size: int, depth: int) -> Iterator[Member]:
    kind = kind_of(path, data[:8] if data else b"")
    if kind and data is not None and depth < MAX_DEPTH:
        yield Member(path, None, size)          # the container itself, listed once
        try:
            for inner, body, inner_size in _OPENERS[kind](data, path):
                yield from _expand(f"{path}!/{inner}", body, inner_size, depth + 1)
        except ArchiveError:
            yield Member(path, data, size)      # unreadable: scan it as plain bytes
        return
    yield Member(path, data, size)


def members(target: Path) -> Iterator[Member]:
    """Every file in the release, nested archives opened."""
    if not target.exists():
        raise ArchiveError(f"{target} does not exist")
    if target.is_dir():
        for file in sorted(p for p in target.rglob("*") if not p.is_symlink() and p.is_file()):
            rel = file.relative_to(target).as_posix()
            size = file.stat().st_size
            data = file.read_bytes() if size <= MAX_FILE_BYTES else None
            yield from _expand(rel, data, size, 0)
        return
    size = target.stat().st_size
    if size > 4 * 1024 ** 3:
        raise ArchiveError(f"{target} is {size / 1024 ** 3:.1f} GB; the limit is 4 GB")
    data = target.read_bytes()
    if kind_of(target.name, data[:8]) is None:
        raise ArchiveError(f"{target.name} is not a directory or a supported archive "
                           f"(.asar, .deb, .zip, .tar.gz and similar)")
    yield from _expand(target.name, data, size, 0)
