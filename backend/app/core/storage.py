"""Path of a stored file, from its storage key. One function for the whole backend.

Before, four services had their own copy (agent_2_service, agent_3_service,
factory_application_service, standard_service). This one keeps the strictest
checks, the ones of standard_service._stored_pdf_path:
- the key must be relative, without "..", in POSIX or Windows form;
- the file must stay inside UPLOAD_DIR;
- no part of the path may be a symbolic link.
"""
import os
from pathlib import Path, PureWindowsPath

from app.core.config import settings


class StoragePathError(ValueError):
    """The storage key does not point to a file inside UPLOAD_DIR."""


def resolve_storage_path(storage_key: str) -> Path:
    """Absolute path of a stored file. Raises StoragePathError when the key is unsafe."""
    if not storage_key or not storage_key.strip():
        raise StoragePathError("Document storage key must not be empty")
    relative_path = Path(storage_key)
    windows_path = PureWindowsPath(storage_key)
    if (relative_path.is_absolute() or windows_path.is_absolute()
            or ".." in relative_path.parts or ".." in windows_path.parts):
        raise StoragePathError("Document storage key resolves outside the upload directory")

    storage_root = Path(settings.UPLOAD_DIR).resolve()
    file_path = storage_root / relative_path
    resolved = file_path.resolve()
    if os.path.commonpath((str(storage_root), str(resolved))) != str(storage_root):
        raise StoragePathError("Document storage key resolves outside the upload directory")
    if resolved == storage_root:
        raise StoragePathError("Document storage key must identify a file")

    current = storage_root
    for part in relative_path.parts:
        current = current / part
        if current.is_symlink():
            raise StoragePathError("Document storage path contains a symbolic link")
    return file_path
