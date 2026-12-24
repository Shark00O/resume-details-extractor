"""ZIP files. Members are streamed to the parent as bytes; nothing is ever written to disk."""
from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator

from .common import LIMITS, ReadError, clean

WANTED = (".pdf", ".docx", ".jpg", ".jpeg", ".png")


def safe_open(data: bytes) -> zipfile.ZipFile:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        z.infolist()
    except Exception:
        raise ReadError("corrupt") from None
    return z


def read_member(z: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> bytes:
    """Read with a hard limit; the sizes written in the ZIP are not trusted."""
    if info.flag_bits & 1:
        raise ReadError("locked")
    if info.file_size > limit or info.file_size > LIMITS["zip_ratio"] * max(info.compress_size, 1024):
        raise ReadError("zip_bomb")
    try:
        with z.open(info) as f:
            out = f.read(limit + 1)
    except Exception:
        raise ReadError("corrupt") from None
    if len(out) > limit:
        raise ReadError("zip_bomb")
    return out


def read(data: bytes) -> Iterator[tuple[dict, bytes]]:
    z = safe_open(data)
    infos = [i for i in z.infolist() if not i.is_dir()]
    if len(infos) > LIMITS["zip_files"]:
        raise ReadError("zip_too_many")
    yield {"t": "info", "pages": 0}, b""
    total = 0
    for info in infos:
        # Only the last part of the name is kept, for display. It is never used as a path.
        name = clean(info.filename.replace("\\", "/").rsplit("/", 1)[-1])[:180] or "unnamed"
        if name.startswith((".", "~$")) or "__MACOSX" in info.filename:
            continue
        if not name.lower().endswith(WANTED):
            yield {"t": "skip", "name": name, "code": "nested_zip" if name.lower().endswith(".zip") else "unsupported"}, b""
            continue
        try:
            body = read_member(z, info, LIMITS["file_bytes"])
        except ReadError as e:
            yield {"t": "skip", "name": name, "code": e.code}, b""
            continue
        total += len(body)
        if total > LIMITS["zip_total"]:
            raise ReadError("zip_bomb")
        yield {"t": "member", "name": name}, body
