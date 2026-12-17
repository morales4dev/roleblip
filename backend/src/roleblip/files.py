"""Durable text replacement shared by local operation stores."""

import os
import tempfile
from pathlib import Path


class FileStorageError(OSError):
    """Report failed persistent reads, validation, writes, or cleanup."""


def write_text_atomically(path: Path, content: str) -> None:
    """Commit complete UTF-8 text before synchronizing its directory entry."""
    descriptor: int | None = None
    temporary_path: Path | None = None
    try:
        descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        temporary_path = Path(temporary_name)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
            descriptor = None
            os.fchmod(stream.fileno(), 0o600)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except (OSError, UnicodeError) as error:
        raise FileStorageError(f"Could not durably save {path}.") from error
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError as error:
                raise FileStorageError(f"Could not clean temporary file for {path}.") from error
