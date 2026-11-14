from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import tarfile
from pathlib import Path

import pytest

from backend.app import storage_export
from backend.app.storage_export import DB_ARCHIVE_PATH, EXPORT_MANIFEST, StorageExportError, create_export_archive, restore_export_archive


@pytest.fixture
def export_archive(migrated_settings):
    asset = migrated_settings.asset_dir / "nested" / "asset.txt"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"verified asset")
    return create_export_archive(migrated_settings).path


def _rewrite_archive(source: Path, destination: Path, mutate) -> None:
    with tarfile.open(source, "r:gz") as archive:
        files = {member.name: archive.extractfile(member).read() for member in archive.getmembers() if member.isfile()}
    mutate(files)
    with tarfile.open(destination, "w:gz") as archive:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))


def _update_manifest(files, mutate) -> None:
    manifest = json.loads(files[EXPORT_MANIFEST])
    mutate(manifest)
    files[EXPORT_MANIFEST] = json.dumps(manifest).encode()


@pytest.mark.parametrize("damage", [
    "missing_manifest", "invalid_manifest", "missing_checksum", "checksum_mismatch", "size_mismatch",
    "missing_database", "unlisted_file", "missing_asset", "unsupported_version", "duplicate_record",
])
def test_force_restore_rejects_invalid_manifest_or_files_without_touching_target(export_archive, tmp_path, damage):
    target = tmp_path / "existing"
    target.mkdir()
    original = target / "myroll.dev.sqlite3"
    original.write_bytes(b"irreplaceable original")
    broken = tmp_path / "broken.tar.gz"

    def mutate(files):
        if damage == "missing_manifest":
            del files[EXPORT_MANIFEST]
        elif damage == "invalid_manifest":
            files[EXPORT_MANIFEST] = b"invalid json"
        elif damage == "missing_checksum":
            _update_manifest(files, lambda manifest: manifest["files"][0].pop("sha256"))
        elif damage == "checksum_mismatch":
            files["assets/nested/asset.txt"] = b"tampered asset"
        elif damage == "size_mismatch":
            _update_manifest(files, lambda manifest: manifest["files"][0].update(byte_size=1))
        elif damage == "missing_database":
            del files[DB_ARCHIVE_PATH]
        elif damage == "unlisted_file":
            files["assets/unlisted.txt"] = b"unexpected"
        elif damage == "missing_asset":
            del files["assets/nested/asset.txt"]
        elif damage == "unsupported_version":
            _update_manifest(files, lambda manifest: manifest.update(format_version=2))
        else:
            _update_manifest(files, lambda manifest: manifest["files"].append(manifest["files"][0]))

    _rewrite_archive(export_archive, broken, mutate)
    with pytest.raises(StorageExportError, match="Export") as error:
        restore_export_archive(broken, target, force=True)
    assert error.value.code == "invalid_export_archive"
    assert original.read_bytes() == b"irreplaceable original"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["broken.tar.gz", "data", "existing"]


@pytest.mark.parametrize("damage", ["garbage", "truncated", "duplicate_path", "symlink", "traversal"])
def test_force_restore_rejects_unsafe_or_corrupt_tar_without_touching_target(export_archive, tmp_path, damage):
    target = tmp_path / "existing"
    target.mkdir()
    sentinel = target / "keep.txt"
    sentinel.write_text("keep")
    broken = tmp_path / "broken.tar.gz"
    if damage == "garbage":
        broken.write_bytes(b"not a gzip tar")
    elif damage == "truncated":
        broken.write_bytes(export_archive.read_bytes()[:100])
    else:
        with tarfile.open(export_archive, "r:gz") as original, tarfile.open(broken, "w:gz") as archive:
            for member in original.getmembers():
                archive.addfile(member, original.extractfile(member) if member.isfile() else None)
            info = tarfile.TarInfo("assets/nested/asset.txt" if damage == "duplicate_path" else "assets/unsafe")
            if damage == "symlink":
                info.type = tarfile.SYMTYPE
                info.linkname = str(sentinel)
            elif damage == "traversal":
                info.name = "assets/../../keep.txt"
            archive.addfile(info, io.BytesIO())
    with pytest.raises(StorageExportError):
        restore_export_archive(broken, target, force=True)
    assert sentinel.read_text() == "keep"


@pytest.mark.parametrize("damage", ["not_sqlite", "broken_page", "missing_schema", "invalid_foreign_key"])
def test_force_restore_validates_database_even_when_hash_matches(export_archive, tmp_path, damage):
    target = tmp_path / "existing"
    target.mkdir()
    (target / "keep.txt").write_text("keep")
    broken = tmp_path / "broken.tar.gz"

    def mutate(files):
        database = tmp_path / "candidate.sqlite3"
        database.write_bytes(files[DB_ARCHIVE_PATH])
        if damage == "not_sqlite":
            database.write_bytes(b"not sqlite")
        elif damage == "broken_page":
            content = bytearray(database.read_bytes())
            content[100] = 255
            database.write_bytes(content)
        elif damage == "missing_schema":
            database.unlink()
            with sqlite3.connect(database) as connection:
                connection.execute("CREATE TABLE unrelated (id INTEGER)")
        else:
            connection = sqlite3.connect(database)
            try:
                connection.execute("CREATE TABLE invalid_reference (campaign_id TEXT REFERENCES campaigns(id))")
                connection.execute("INSERT INTO invalid_reference VALUES ('missing')")
                connection.commit()
            finally:
                connection.close()
        files[DB_ARCHIVE_PATH] = database.read_bytes()
        _update_manifest(files, lambda manifest: next(record for record in manifest["files"] if record["path"] == DB_ARCHIVE_PATH).update(
            byte_size=len(files[DB_ARCHIVE_PATH]), sha256=hashlib.sha256(files[DB_ARCHIVE_PATH]).hexdigest(),
        ))

    _rewrite_archive(export_archive, broken, mutate)
    with pytest.raises(StorageExportError) as error:
        restore_export_archive(broken, target, force=True)
    assert error.value.code == "invalid_export_archive"
    assert (target / "keep.txt").read_text() == "keep"


def test_failed_validation_does_not_create_target(tmp_path):
    broken = tmp_path / "broken.tar.gz"
    broken.write_bytes(b"not tar")
    target = tmp_path / "new-target"
    with pytest.raises(StorageExportError):
        restore_export_archive(broken, target)
    assert not target.exists()
    assert not list(tmp_path.glob(".new-target.restore-*"))


def test_force_restore_replaces_target_only_after_successful_validation(export_archive, tmp_path):
    target = tmp_path / "existing"
    target.mkdir()
    (target / "old.txt").write_text("old")
    # Also exercise an archive stored inside the directory being replaced.
    source = target / "export.tar.gz"
    source.write_bytes(export_archive.read_bytes())
    restore_export_archive(source, target, force=True)
    assert not (target / "old.txt").exists()
    assert (target / "assets/nested/asset.txt").read_bytes() == b"verified asset"
    with sqlite3.connect(target / "myroll.dev.sqlite3") as connection:
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    assert not list(tmp_path.glob(".existing.*"))


def test_force_restore_rolls_back_failed_replacement(export_archive, tmp_path, monkeypatch):
    target = tmp_path / "existing"
    target.mkdir()
    (target / "keep.txt").write_bytes(b"original bytes")
    original_replace = storage_export.os.replace

    def fail_install(source, destination):
        if Path(source).name == "data" and Path(destination) == target:
            raise OSError("injected install failure")
        return original_replace(source, destination)

    monkeypatch.setattr(storage_export.os, "replace", fail_install)
    with pytest.raises(StorageExportError) as error:
        restore_export_archive(export_archive, target, force=True)
    assert error.value.code == "restore_failed"
    assert (target / "keep.txt").read_bytes() == b"original bytes"
    assert not list(tmp_path.glob(".existing.*"))


def test_force_restore_retains_original_backup_if_rollback_also_fails(export_archive, tmp_path, monkeypatch):
    target = tmp_path / "existing"
    target.mkdir()
    (target / "keep.txt").write_bytes(b"original bytes")
    original_replace = storage_export.os.replace

    def fail_install_and_rollback(source, destination):
        if Path(destination) == target:
            raise OSError("injected replacement and rollback failure")
        return original_replace(source, destination)

    monkeypatch.setattr(storage_export.os, "replace", fail_install_and_rollback)
    with pytest.raises(StorageExportError) as error:
        restore_export_archive(export_archive, target, force=True)
    assert error.value.code == "restore_rollback_failed"
    backups = list(tmp_path.glob(".existing.before-restore-*"))
    assert len(backups) == 1
    assert str(backups[0]) in error.value.message
    assert (backups[0] / "keep.txt").read_bytes() == b"original bytes"
