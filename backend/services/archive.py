"""Pre-split originals are archived, then deleted after a retention window.

Splitting keeps the original until it is archived here, so a bad split point
can be undone: the archived file is restored, or the two parts are merged
back together. Files older than ``archive_retention_days`` (7 by default) are
purged by a periodic sweep.
"""
from __future__ import annotations

import logging
import os
import shutil
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from models import ArchivedFile
from services.settings_store import get_setting

logger = logging.getLogger("splitarr.archive")

#: Default archive lives beside the source as a hidden folder. Plex and Sonarr
#: both ignore dot directories, and a rename on the same filesystem is instant.
ARCHIVE_DIR_NAME = ".splitarr-archive"
DEFAULT_RETENTION_DAYS = 7


def retention_days(db: Session) -> int:
    raw = get_setting(db, "archive_retention_days", DEFAULT_RETENTION_DAYS)
    try:
        days = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_RETENTION_DAYS
    return max(0, days)


def archive_enabled(db: Session) -> bool:
    return bool(get_setting(db, "archive_original", True))


def resolve_archive_folder(db: Session, source_path: str) -> str:
    configured = get_setting(db, "archive_folder", "")
    if isinstance(configured, str) and configured.strip():
        return os.path.abspath(os.path.expanduser(configured.strip()))
    return os.path.join(
        os.path.dirname(os.path.abspath(source_path)), ARCHIVE_DIR_NAME
    )


def archive_folder_source(db: Session) -> str:
    configured = get_setting(db, "archive_folder", "")
    return "setting" if isinstance(configured, str) and configured.strip() else "source"


def _unique_target(folder: str, name: str) -> str:
    target = os.path.join(folder, name)
    if not os.path.exists(target):
        return target
    stem, extension = os.path.splitext(name)
    for index in range(1, 1000):
        candidate = os.path.join(folder, f"{stem}.{index}{extension}")
        if not os.path.exists(candidate):
            return candidate
    raise FileExistsError(f"No free archive name for {name}")


def archived_for(db: Session, original_path: Optional[str]) -> Optional[ArchivedFile]:
    """The newest archive row whose file is still on disk."""
    if not original_path:
        return None
    rows = (
        db.query(ArchivedFile)
        .filter(ArchivedFile.original_path == original_path)
        .order_by(ArchivedFile.id.desc())
        .all()
    )
    for row in rows:
        if row.archive_path and os.path.exists(row.archive_path):
            return row
    return None


def archive_file(
    db: Session, source_path: Optional[str], *, split_job_id: Optional[int] = None
) -> Optional[str]:
    """Move a file into the archive and remember where it came from."""
    if not source_path or not os.path.exists(source_path):
        return None

    folder = resolve_archive_folder(db, source_path)
    os.makedirs(folder, exist_ok=True)
    target = _unique_target(folder, os.path.basename(source_path))
    size = None
    try:
        size = os.path.getsize(source_path)
    except OSError:
        pass

    # shutil.move renames inside one filesystem and copies across mounts, so an
    # archive folder on another volume still works.
    shutil.move(source_path, target)
    db.add(
        ArchivedFile(
            original_path=os.path.abspath(source_path),
            archive_path=target,
            split_job_id=split_job_id,
            file_size=size,
        )
    )
    db.commit()
    return target


def restore_original(db: Session, original_path: Optional[str]) -> Optional[str]:
    """Move an archived original back to where it came from."""
    row = archived_for(db, original_path)
    if row is None or not original_path:
        return None
    os.makedirs(os.path.dirname(os.path.abspath(original_path)), exist_ok=True)
    shutil.move(row.archive_path, original_path)
    db.delete(row)
    db.commit()
    return original_path


def purge_expired(db: Session, now: Optional[datetime] = None) -> list[str]:
    """Delete archived files past the retention window. Returns removed paths."""
    days = retention_days(db)
    if days <= 0:
        return []
    cutoff = (now or datetime.utcnow()) - timedelta(days=days)
    removed: list[str] = []
    for row in db.query(ArchivedFile).all():
        if not row.archive_path or not os.path.exists(row.archive_path):
            db.delete(row)
            continue
        archived_at = row.archived_at
        if archived_at is None:
            try:
                archived_at = datetime.utcfromtimestamp(
                    os.path.getmtime(row.archive_path)
                )
            except OSError:
                archived_at = datetime.utcnow()
        if archived_at > cutoff:
            continue
        try:
            os.remove(row.archive_path)
            removed.append(row.archive_path)
        except OSError:
            logger.warning("Could not purge archived file %s", row.archive_path)
            continue
        db.delete(row)
    db.commit()
    return removed


def list_archived(db: Session) -> list[dict]:
    """Archive rows for the UI, oldest first, with a missing-file marker."""
    rows = db.query(ArchivedFile).order_by(ArchivedFile.id).all()
    result = []
    for row in rows:
        result.append(
            {
                "id": row.id,
                "original_path": row.original_path,
                "archive_path": row.archive_path,
                "split_job_id": row.split_job_id,
                "file_size": row.file_size,
                "archived_at": row.archived_at,
                "exists": bool(row.archive_path and os.path.exists(row.archive_path)),
            }
        )
    return result
