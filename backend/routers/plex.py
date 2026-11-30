"""Plex account linking (PIN OAuth) and library-scan triggers."""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from schemas import (
    PlexOAuthPollOut,
    PlexOAuthStartOut,
    PlexSettingsUpdate,
    PlexStatusOut,
)
from services import plex
from services.settings_store import get_setting, set_setting

logger = logging.getLogger("splitarr.plex.api")

router = APIRouter()


@router.get("/status", response_model=PlexStatusOut)
def plex_status(db: Session = Depends(get_db)):
    """Link state without ever returning the token."""
    raw_media_root = get_setting(db, "plex_media_root", "")
    return PlexStatusOut(
        linked=plex.is_linked(db),
        account_name=get_setting(db, "plex_account_name", None) or None,
        server_name=get_setting(db, "plex_server_name", None) or None,
        server_url=plex.server_url(db) or None,
        machine_id=get_setting(db, "plex_machine_id", None) or None,
        media_root=raw_media_root if isinstance(raw_media_root, str) and raw_media_root else None,
        refresh_on_split=bool(get_setting(db, "plex_refresh_on_split", True)),
        last_status=get_setting(db, "plex_last_status", None) or None,
        last_at=get_setting(db, "plex_last_at", None) or None,
    )


@router.post("/oauth/start", response_model=PlexOAuthStartOut)
def start_oauth(db: Session = Depends(get_db)):
    """Create a Plex PIN; the caller opens ``auth_url`` to authorise."""
    try:
        payload = plex.start_oauth(db)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Plex link failed: {exc}")
    return PlexOAuthStartOut(**payload)


@router.get("/oauth/poll/{pin_id}", response_model=PlexOAuthPollOut)
def poll_oauth(pin_id: int, db: Session = Depends(get_db)):
    try:
        payload = plex.poll_oauth(db, pin_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Plex link failed: {exc}")
    return PlexOAuthPollOut(**payload)


@router.put("/settings", response_model=PlexStatusOut)
def update_plex_settings(body: PlexSettingsUpdate, db: Session = Depends(get_db)):
    """Manual overrides for a discovered server and the auto-scan toggle."""
    if body.server_url is not None:
        set_setting(db, "plex_server_url", body.server_url.strip().rstrip("/"))
    if body.media_root is not None:
        set_setting(db, "plex_media_root", body.media_root.strip().rstrip("/"))
    if body.refresh_on_split is not None:
        set_setting(db, "plex_refresh_on_split", bool(body.refresh_on_split))
    return plex_status(db)


@router.delete("/link", response_model=PlexStatusOut)
def unlink(db: Session = Depends(get_db)):
    plex.unlink(db)
    return plex_status(db)


@router.post("/refresh", response_model=PlexStatusOut)
def refresh(db: Session = Depends(get_db)):
    """Rescan now, even when the automatic post-split scan is off."""
    if not plex.is_linked(db):
        raise HTTPException(status_code=400, detail="Plex is not linked")
    plex.refresh_media_paths(db, [])
    return plex_status(db)
