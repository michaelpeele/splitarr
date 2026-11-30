import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from models import Setting
from services import archive, plex, publish
from services.runtime_heuristic import positive_number
from services.runtime_threshold import GLOBAL_THRESHOLD_DEFAULTS
from services.settings_store import get_setting as get_setting_value
import json

router = APIRouter()

PATH_SETTING_KEYS = ("output_folder", "archive_folder")


def _folder_setting(db: Session, key: str) -> str:
    value = get_setting_value(db, key, "")
    return value.strip() if isinstance(value, str) else ""


def _resolved_output_folder(db: Session) -> dict:
    """Resolve the split output folder the same way the splitter does."""
    configured = get_setting_value(db, "output_folder", "")
    env_folder = (os.getenv("OUTPUT_DIR", "") or "").strip()
    if isinstance(configured, str) and configured.strip():
        folder = os.path.abspath(os.path.expanduser(configured.strip()))
        source = "setting"
    elif env_folder:
        folder = os.path.abspath(os.path.expanduser(env_folder))
        source = "env"
    else:
        folder = ""
        source = "media"
    return {
        "output_folder": folder,
        "output_folder_source": source,
        "output_folder_exists": bool(folder) and os.path.isdir(folder),
        "host_output_folder": (os.getenv("HOST_OUTPUT_DIR", "") or "").strip() or None,
    }


@router.get("")
def get_all_settings(db: Session = Depends(get_db)):
    rows = db.query(Setting).all()
    result = {}
    for r in rows:
        try:
            result[r.key] = json.loads(r.value)
        except json.JSONDecodeError:
            result[r.key] = r.value
    return result


@router.get("/paths")
def get_paths(db: Session = Depends(get_db)):
    """Where split outputs and archives land, in container and host terms."""
    payload = _resolved_output_folder(db)
    payload.update(
        {
            "output_mode": publish.output_mode(db),
            "archive_folder": _folder_setting(db, "archive_folder"),
            "archive_folder_source": archive.archive_folder_source(db),
            "archive_retention_days": archive.retention_days(db),
            "archive_original": archive.archive_enabled(db),
            "host_media_folder": (os.getenv("HOST_MEDIA_DIR", "") or "").strip()
            or None,
            "plex_linked": plex.is_linked(db),
            "plex_account_name": get_setting_value(db, "plex_account_name", None)
            or None,
            "plex_server_name": get_setting_value(db, "plex_server_name", None)
            or None,
            "plex_refresh_on_split": bool(
                get_setting_value(db, "plex_refresh_on_split", True)
            ),
        }
    )
    return payload


@router.get("/{key}")
def get_setting(key: str, db: Session = Depends(get_db)):
    row = db.get(Setting, key)
    if not row:
        raise HTTPException(status_code=404, detail="Setting not found")
    try:
        return {row.key: json.loads(row.value)}
    except json.JSONDecodeError:
        return {row.key: row.value}


def _validated_folder(value: dict) -> str:
    """A folder setting: empty clears it, a path is created and write-checked."""
    folder = value.get("value")
    if not isinstance(folder, str):
        raise HTTPException(status_code=422, detail="Folder must be a path string")
    folder = folder.strip()
    if not folder:
        return ""
    folder = os.path.abspath(os.path.expanduser(folder))
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as exc:
        raise HTTPException(
            status_code=422, detail=f"Cannot create folder: {exc}"
        )
    if not os.access(folder, os.W_OK):
        raise HTTPException(status_code=422, detail="Folder is not writable")
    return folder


@router.put("/{key}")
def update_setting(key: str, value: dict, db: Session = Depends(get_db)):
    if key in PATH_SETTING_KEYS:
        name = "output" if key == "output_folder" else "archive"
        try:
            folder = _validated_folder(value)
        except HTTPException as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail=str(exc.detail).replace("Folder", f"{name.title()} folder"),
            )
        value = {"value": folder}
    elif key == "output_mode":
        mode = value.get("value")
        if mode not in publish.OUTPUT_MODES:
            raise HTTPException(
                status_code=422, detail="output_mode must be 'source' or 'folder'"
            )
        value = {"value": mode}
    elif key == "archive_retention_days":
        try:
            days = int(value.get("value"))
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=422, detail="archive_retention_days must be a whole number"
            )
        if days < 0 or days > 3650:
            raise HTTPException(
                status_code=422,
                detail="archive_retention_days must be between 0 and 3650",
            )
        value = {"value": days}
    elif key in ("archive_original", "plex_refresh_on_split"):
        value = {"value": bool(value.get("value"))}
    elif key == "plex_media_root":
        root = value.get("value")
        if not isinstance(root, str):
            raise HTTPException(status_code=422, detail="plex_media_root must be a path")
        value = {"value": root.strip().rstrip("/")}
    elif key in GLOBAL_THRESHOLD_DEFAULTS:
        number = positive_number(value.get("value"))
        if number is None:
            raise HTTPException(
                status_code=422, detail=f"{key} must be a positive number"
            )
        value = {"value": number}
    row = db.get(Setting, key)
    serialized = json.dumps(value)
    if not row:
        row = Setting(key=key, value=serialized)
        db.add(row)
    else:
        row.value = serialized
    db.commit()
    return {key: value}
