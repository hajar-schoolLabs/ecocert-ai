"""The shared storage path check (app/core/storage.py)."""
import pytest

from app.core import storage
from app.core.storage import StoragePathError, resolve_storage_path


@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.settings, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


def test_a_relative_key_gives_a_path_inside_the_storage(upload_dir):
    assert resolve_storage_path("applications/1/EMISSION/a.pdf") == upload_dir.resolve() / "applications/1/EMISSION/a.pdf"


@pytest.mark.parametrize("key", ["", "  ", "../outside.pdf", "/etc/passwd", "C:\Windows\a.pdf", "a/../../b.pdf", "."])
def test_unsafe_keys_are_refused(key):
    with pytest.raises(StoragePathError):
        resolve_storage_path(key)


def test_a_symbolic_link_is_refused(upload_dir):
    target = upload_dir / "real.pdf"
    target.write_bytes(b"%PDF-")
    (upload_dir / "link.pdf").symlink_to(target)

    with pytest.raises(StoragePathError, match="symbolic link"):
        resolve_storage_path("link.pdf")
