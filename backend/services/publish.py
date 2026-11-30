"""Where a split writes, and what happens to the files afterwards.

Default behaviour: outputs land beside the source file (so the library folder
is the one Plex watches), the original moves to the archive, and Plex is asked
to rescan that folder. Every step after the split itself is best effort: a
failed archive or an unreachable Plex server must not turn a good split into a
failed job.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from sqlalchemy.orm import Session

from services import archive, plex
from services.settings_store import get_setting

logger = logging.getLogger("splitarr.publish")

OUTPUT_MODES = ("source", "folder")


def output_mode(db: Session) -> str:
    """``source`` writes beside the media file; ``folder`` uses the configured one."""
    value = get_setting(db, "output_mode", "source")
    return value if value in OUTPUT_MODES else "source"


def configured_output_folder(db: Session) -> str:
    configured = get_setting(db, "output_folder", "")
    if isinstance(configured, str) and configured.strip():
        return os.path.abspath(os.path.expanduser(configured.strip()))
    env_folder = (os.getenv("OUTPUT_DIR", "") or "").strip()
    return os.path.abspath(os.path.expanduser(env_folder)) if env_folder else ""


def resolve_output_dir(db: Session, source_path: str) -> tuple[str, str]:
    """Return ``(folder, placement)`` for a split's output files.

    ``placement`` is ``source``, ``folder`` or ``folder-fallback`` (the media
    folder was not writable, so the configured output folder was used).
    """
    source_dir = os.path.dirname(os.path.abspath(source_path)) if source_path else ""
    if output_mode(db) == "folder":
        folder = configured_output_folder(db)
        if folder:
            return folder, "folder"
        return source_dir, "source"

    if source_dir and os.access(source_dir, os.W_OK):
        return source_dir, "source"

    folder = configured_output_folder(db)
    if folder:
        return folder, "folder-fallback"
    return source_dir, "source"


def plex_refresh_enabled(db: Session) -> bool:
    return bool(get_setting(db, "plex_refresh_on_split", True))


def refresh_plex(db: Session, paths: list[str]) -> str:
    """Ask Plex to rescan the given container paths. Never raises."""
    if not plex_refresh_enabled(db) or not plex.is_linked(db):
        return ""
    try:
        return plex.refresh_media_paths(db, paths)
    except Exception:
        logger.warning("Plex refresh failed", exc_info=True)
        return "Plex refresh failed"


def after_split(
    db: Session,
    job,
    source_path: str,
    output_paths: list[str],
    placement: str,
) -> str:
    """Archive the original, purge expired archives, and trigger Plex."""
    notes: list[str] = []
    if placement == "folder-fallback":
        notes.append("source folder not writable; wrote to the output folder")

    if archive.archive_enabled(db):
        try:
            archived = archive.archive_file(
                db, source_path, split_job_id=getattr(job, "id", None)
            )
            if archived:
                job.archived_path = archived
                notes.append(f"original archived to {os.path.dirname(archived)}")
            else:
                notes.append("original not found to archive")
        except Exception as exc:
            logger.warning("Could not archive the split source", exc_info=True)
            notes.append(f"archive failed: {exc}")

    try:
        purged = archive.purge_expired(db)
        if purged:
            notes.append(f"{len(purged)} expired archive file(s) purged")
    except Exception:
        logger.warning("Archive purge failed", exc_info=True)

    folder: Optional[str] = os.path.dirname(output_paths[0]) if output_paths else None
    status = refresh_plex(db, [folder] if folder else [])
    if status:
        notes.append(status)

    return " · ".join(notes)
