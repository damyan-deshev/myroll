from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from backend.app.db.backup import backup_existing_database
from backend.app.settings import Settings, get_settings


EXPORT_MANIFEST = "myroll-export.json"
DB_ARCHIVE_PATH = "db/myroll.sqlite3"
EXPORT_SUFFIX = ".export.tar.gz"


class StorageExportError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass(frozen=True)
class StorageArtifact:
    archive_name: str
    path: Path
    byte_size: int
    created_at: str


def timestamp_for_filename() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def iso_from_timestamp(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def directory_size(path: Path, *, exclude_tmp: bool = False) -> int:
    if not path.exists():
        return 0
    total = 0
    for child in path.rglob("*"):
        if exclude_tmp and ".tmp" in child.parts:
            continue
        if child.is_file():
            total += child.stat().st_size
    return total


def latest_file(path: Path, pattern: str) -> Path | None:
    if not path.exists():
        return None
    files = [candidate for candidate in path.glob(pattern) if candidate.is_file()]
    return max(files, key=lambda item: item.stat().st_mtime) if files else None


def profile_hint(settings: Settings) -> str:
    try:
        relative = settings.data_dir.relative_to(settings.project_root)
        if relative.parts[:2] == ("data", "demo"):
            return "demo"
    except ValueError:
        pass
    return "dev"


def backup_database(settings: Settings | None = None) -> Path | None:
    return backup_existing_database(settings or get_settings())


def _sqlite_snapshot(settings: Settings, out_path: Path) -> None:
    if not settings.db_path.exists() or settings.db_path.stat().st_size == 0:
        raise StorageExportError(404, "database_not_found", "Database file does not exist")
    try:
        source = sqlite3.connect(f"file:{settings.db_path}?mode=ro", uri=True)
        target = sqlite3.connect(out_path)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
    except sqlite3.Error as exc:
        raise StorageExportError(500, "database_backup_failed", "Database snapshot failed") from exc


def _redact_llm_payloads(db_snapshot: Path) -> None:
    try:
        connection = sqlite3.connect(db_snapshot)
        try:
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name IN ('llm_runs', 'llm_context_packages', 'llm_provider_profiles', 'public_snippets')"
                ).fetchall()
            }
            if "llm_runs" in tables:
                connection.execute(
                    """
                    UPDATE llm_runs
                    SET request_json = NULL,
                        response_text = NULL,
                        normalized_output_json = NULL
                    """
                )
            if "llm_context_packages" in tables:
                connection.execute(
                    """
                    UPDATE llm_context_packages
                    SET rendered_prompt = '[redacted for export]',
                        source_refs_json = '[]',
                        context_options_json = '{}'
                    """
                )
            if "llm_provider_profiles" in tables:
                connection.execute(
                    """
                    UPDATE llm_provider_profiles
                    SET last_probe_result_json = NULL
                    """
                )
            if "public_snippets" in tables:
                connection.execute(
                    """
                    UPDATE public_snippets
                    SET creation_source = 'manual',
                        source_llm_run_id = NULL,
                        source_draft_hash = NULL,
                        safety_warnings_json = '[]'
                    """
                )
            connection.commit()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise StorageExportError(500, "database_export_redaction_failed", "Database export redaction failed") from exc


def _tar_add_bytes(archive: tarfile.TarFile, name: str, payload: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(payload)
    info.mtime = int(datetime.now(UTC).timestamp())
    archive.addfile(info, io.BytesIO(payload))


def _iter_asset_files(asset_dir: Path) -> list[Path]:
    if not asset_dir.exists():
        return []
    return sorted(
        path
        for path in asset_dir.rglob("*")
        if path.is_file() and ".tmp" not in path.relative_to(asset_dir).parts
    )


def create_export_archive(settings: Settings | None = None, *, timestamp: str | None = None, include_llm_history: bool = False) -> StorageArtifact:
    resolved = settings or get_settings()
    resolved.ensure_directories()
    stamp = timestamp or timestamp_for_filename()
    archive_name = f"myroll.{stamp}{EXPORT_SUFFIX}"
    final_path = resolved.export_dir / archive_name
    if final_path.exists():
        raise StorageExportError(409, "export_exists", "Export archive already exists")

    with tempfile.TemporaryDirectory(prefix="myroll-export-", dir=resolved.export_dir) as tmp_raw:
        tmp_dir = Path(tmp_raw)
        db_snapshot = tmp_dir / "myroll.sqlite3"
        _sqlite_snapshot(resolved, db_snapshot)
        if not include_llm_history:
            _redact_llm_payloads(db_snapshot)
        tmp_archive = tmp_dir / f"{archive_name}.tmp"
        files: list[dict[str, Any]] = []

        with tarfile.open(tmp_archive, "w:gz") as archive:
            db_bytes = db_snapshot.stat().st_size
            archive.add(db_snapshot, arcname=DB_ARCHIVE_PATH)
            files.append(
                {
                    "path": DB_ARCHIVE_PATH,
                    "kind": "database",
                    "byte_size": db_bytes,
                    "sha256": sha256_file(db_snapshot),
                }
            )

            for asset_path in _iter_asset_files(resolved.asset_dir):
                relative = asset_path.relative_to(resolved.asset_dir).as_posix()
                archive_path = f"assets/{relative}"
                archive.add(asset_path, arcname=archive_path)
                files.append(
                    {
                        "path": archive_path,
                        "kind": "asset",
                        "byte_size": asset_path.stat().st_size,
                        "sha256": sha256_file(asset_path),
                    }
                )

            manifest = {
                "app": resolved.app_name,
                "version": resolved.app_version,
                "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "archive_name": archive_name,
                "format_version": 1,
                "database_path": DB_ARCHIVE_PATH,
                "asset_root": "assets",
                "llm_payloads_included": include_llm_history,
                "files": files,
            }
            _tar_add_bytes(archive, EXPORT_MANIFEST, json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8"))

        os.replace(tmp_archive, final_path)

    return StorageArtifact(
        archive_name=archive_name,
        path=final_path,
        byte_size=final_path.stat().st_size,
        created_at=iso_from_timestamp(final_path),
    )


def _validate_archive_member(member: tarfile.TarInfo) -> PurePosixPath:
    name = member.name
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not name or path.as_posix() != name:
        raise StorageExportError(400, "invalid_export_archive", "Export archive contains an unsafe path")
    if not (member.isfile() or member.isdir()):
        raise StorageExportError(400, "invalid_export_archive", "Export archive contains unsupported entries")
    if member.isfile() and name not in {EXPORT_MANIFEST, DB_ARCHIVE_PATH} and not name.startswith("assets/"):
        raise StorageExportError(400, "invalid_export_archive", "Export archive contains unexpected files")
    return path


def _extract_validated_export(source: Path, stage: Path) -> None:
    """Validate the complete archive and restored database before publishing it."""
    try:
        with tarfile.open(source, "r:gz") as archive:
            members = archive.getmembers()
            names: set[str] = set()
            file_members: dict[str, tarfile.TarInfo] = {}
            for member in members:
                _validate_archive_member(member)
                if member.name in names:
                    raise ValueError("Export archive contains duplicate paths")
                names.add(member.name)
                if member.isfile():
                    file_members[member.name] = member

            manifest_member = file_members.get(EXPORT_MANIFEST)
            if manifest_member is None:
                raise ValueError("Export archive is missing its manifest")
            manifest_file = archive.extractfile(manifest_member)
            if manifest_file is None:
                raise ValueError("Export manifest is unreadable")
            with manifest_file:
                manifest_bytes = manifest_file.read()
            manifest = json.loads(manifest_bytes)
            if (
                not isinstance(manifest, dict)
                or type(manifest.get("format_version")) is not int
                or manifest["format_version"] != 1
                or manifest.get("database_path") != DB_ARCHIVE_PATH
                or manifest.get("asset_root") != "assets"
                or not isinstance(manifest.get("files"), list)
            ):
                raise ValueError("Export manifest format is invalid or unsupported")

            records: dict[str, dict[str, Any]] = {}
            for record in manifest["files"]:
                if not isinstance(record, dict):
                    raise ValueError("Export manifest file record is invalid")
                name = record.get("path")
                checksum = record.get("sha256")
                if (
                    not isinstance(name, str)
                    or name == EXPORT_MANIFEST
                    or name in records
                    or name not in file_members
                    or type(record.get("byte_size")) is not int
                    or record["byte_size"] < 0
                    or not isinstance(checksum, str)
                    or len(checksum) != 64
                    or any(char not in "0123456789abcdef" for char in checksum)
                ):
                    raise ValueError("Export manifest file record is invalid")
                records[name] = record
            if DB_ARCHIVE_PATH not in records or set(records) != set(file_members) - {EXPORT_MANIFEST}:
                raise ValueError("Export manifest does not match the archive files")

            (stage / "assets").mkdir()
            for name, record in records.items():
                member = file_members[name]
                if member.size != record["byte_size"]:
                    raise ValueError("Export file size does not match its manifest")
                destination = stage / ("myroll.dev.sqlite3" if name == DB_ARCHIVE_PATH else name)
                destination.parent.mkdir(parents=True, exist_ok=True)
                extracted = archive.extractfile(member)
                if extracted is None:
                    raise ValueError("Export archive contains unreadable files")
                with extracted, destination.open("wb") as output:
                    shutil.copyfileobj(extracted, output)
                if destination.stat().st_size != record["byte_size"] or sha256_file(destination) != record["sha256"]:
                    raise ValueError("Export file checksum does not match its manifest")
            (stage / "restored-export-manifest.json").write_bytes(manifest_bytes)

        database = stage / "myroll.dev.sqlite3"
        with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
            if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Export database failed SQLite integrity validation")
            if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise ValueError("Export database contains invalid foreign keys")
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if not {"alembic_version", "campaigns", "assets"} <= tables:
                raise ValueError("Export database is missing Myroll tables")
            if not connection.execute("SELECT version_num FROM alembic_version").fetchone():
                raise ValueError("Export database is missing its schema version")
    except (tarfile.TarError, EOFError, UnicodeError, ValueError, sqlite3.Error) as exc:
        raise StorageExportError(400, "invalid_export_archive", f"Export validation failed: {exc}") from exc


def restore_export_archive(archive_path: Path, target_data_dir: Path, *, force: bool = False) -> Path:
    source = archive_path.expanduser().resolve()
    target = target_data_dir.expanduser().resolve()
    if not source.exists() or not source.is_file():
        raise StorageExportError(404, "export_not_found", "Export archive not found")
    if target.exists() and not target.is_dir():
        raise StorageExportError(409, "invalid_restore_target", "Target data path is not a directory")
    if target.exists() and any(target.iterdir()) and not force:
        raise StorageExportError(409, "target_not_empty", "Target data directory is not empty")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=f".{target.name}.restore-", dir=target.parent) as tmp_raw:
            stage = Path(tmp_raw) / "data"
            stage.mkdir()
            _extract_validated_export(source, stage)
            backup: Path | None = None
            if target.exists():
                if any(target.iterdir()) and not force:
                    raise StorageExportError(409, "target_not_empty", "Target data directory is not empty")
                backup = Path(tempfile.mkdtemp(prefix=f".{target.name}.before-restore-", dir=target.parent))
                backup.rmdir()
                os.replace(target, backup)
            try:
                os.replace(stage, target)
            except OSError as exc:
                if backup is not None:
                    try:
                        os.replace(backup, target)
                    except OSError as rollback_error:
                        raise StorageExportError(
                            500, "restore_rollback_failed", f"Restore failed; original data is preserved at {backup}"
                        ) from rollback_error
                raise StorageExportError(500, "restore_failed", "Restore replacement failed; original target was preserved") from exc
            if backup is not None:
                # A cleanup failure must never undo a successful restore or remove the new data.
                shutil.rmtree(backup, ignore_errors=True)
    except OSError as exc:
        raise StorageExportError(500, "restore_failed", "Restore could not read or write its files; original target was preserved") from exc
    return target
