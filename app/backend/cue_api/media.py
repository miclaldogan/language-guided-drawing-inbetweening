"""Media store: drawings, frame archives and videos live in files, metadata in PostgreSQL.

Write order (validated in ``database/validation/test_media_protocol.py``): the file is written
first (temp file, fsync, atomic rename) and the row second; deletion removes the row first and
the file after commit. A crash in between leaves at most an unreferenced file, never a row
that points at nothing.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Protocol

_EXTENSIONS = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "video/mp4": "mp4",
    "application/zip": "zip",
}


def new_storage_key(content_type: str) -> str:
    """Opaque relative key; it is never derived from user input and grants no access."""
    name = uuid.uuid4().hex
    return f"assets/{name[:2]}/{name}.{_EXTENSIONS[content_type]}"


class MediaStore(Protocol):
    def put(self, key: str, data: bytes) -> None: ...

    def exists(self, key: str) -> bool: ...

    def read(self, key: str) -> bytes: ...

    def path(self, key: str) -> Path: ...

    def delete(self, key: str) -> None: ...

    def writable(self) -> bool: ...


class LocalMediaStore:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()
        (self.root / "tmp").mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        target = (self.root / key).resolve()
        if not target.is_relative_to(self.root):
            raise ValueError("storage key escapes the media root")
        return target

    def put(self, key: str, data: bytes) -> None:
        final = self.path(key)
        tmp = self.root / "tmp" / uuid.uuid4().hex
        try:
            with open(tmp, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            final.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp, final)
        finally:
            tmp.unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self.path(key).is_file()

    def read(self, key: str) -> bytes:
        return self.path(key).read_bytes()

    def delete(self, key: str) -> None:
        self.path(key).unlink(missing_ok=True)

    def writable(self) -> bool:
        return os.access(self.root / "tmp", os.W_OK)
