"""Optional Plex account link and path-scoped library refreshes.

The link uses Plex's PIN OAuth flow (the same flow Curatarr uses):

1. ``POST /api/v2/pins`` creates a PIN and returns its id and code.
2. The browser opens ``https://app.plex.tv/auth#?clientID=...&code=...``.
3. ``GET /api/v2/pins/{id}`` returns ``authToken`` once the account authorises.

With a token we can ask a server to rescan one folder
(``/library/sections/{key}/refresh?path=...&force=1``), which is what Sonarr
does after importing a file. No Sonarr (or other manager) is needed: Plex reads
the filesystem, so a finished split next to its source only needs a scan.
"""
from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from services.settings_store import get_setting, set_setting

logger = logging.getLogger("splitarr.plex")

PLEX_TV_API = "https://plex.tv/api/v2"
PRODUCT = "Splitarr"
VERSION = "1.0"
TIMEOUT_SECONDS = 15

#: Container path root of the writable media mount, used to translate a path
#: the container sees into the path Plex indexed.
CONTAINER_MEDIA_ROOT = "/media"


def _headers(client_id: str, token: Optional[str] = None) -> dict:
    headers = {
        "Accept": "application/json",
        "X-Plex-Client-Identifier": client_id,
        "X-Plex-Product": PRODUCT,
        "X-Plex-Version": VERSION,
    }
    if token:
        headers["X-Plex-Token"] = token
    return headers


def _request_json(
    url: str,
    *,
    method: str = "GET",
    headers: Optional[dict] = None,
    data: Optional[bytes] = None,
    timeout: int = TIMEOUT_SECONDS,
):
    request = urllib.request.Request(
        url, method=method, headers=headers or {}, data=data
    )
    if method == "POST" and data is None:
        # Plex rejects a POST without a body length on some versions.
        request.data = b""
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = response.read().decode("utf-8", "replace")
    return json.loads(payload) if payload.strip() else {}


def client_id(db: Session) -> str:
    """Stable identifier for this install; created on first use."""
    value = get_setting(db, "plex_client_id", "")
    if isinstance(value, str) and value.strip():
        return value.strip()
    value = str(uuid.uuid4())
    set_setting(db, "plex_client_id", value)
    return value


def token(db: Session) -> str:
    value = get_setting(db, "plex_token", "")
    return value.strip() if isinstance(value, str) else ""


def server_url(db: Session) -> str:
    value = get_setting(db, "plex_server_url", "")
    return value.strip().rstrip("/") if isinstance(value, str) else ""


def is_linked(db: Session) -> bool:
    return bool(token(db) and server_url(db))


# --- OAuth ---------------------------------------------------------------


def start_oauth(db: Session) -> dict:
    """Create a PIN and return the app URL the user must authorise."""
    cid = client_id(db)
    payload = _request_json(
        f"{PLEX_TV_API}/pins?strong=true",
        method="POST",
        headers=_headers(cid),
    )
    pin_id = payload.get("id")
    code = payload.get("code")
    if pin_id is None or not code:
        raise RuntimeError("Plex returned an unexpected PIN response.")

    auth_url = (
        f"https://app.plex.tv/auth#?clientID={urllib.parse.quote(cid)}"
        f"&code={urllib.parse.quote(str(code))}"
        "&context%5Bdevice%5D%5Bproduct%5D=Splitarr"
    )
    set_setting(db, "plex_pending_pin", int(pin_id))
    return {"pin_id": int(pin_id), "auth_url": auth_url}


def poll_oauth(db: Session, pin_id: int) -> dict:
    """Check a PIN once. When Plex issued a token, persist the link."""
    cid = client_id(db)
    payload = _request_json(
        f"{PLEX_TV_API}/pins/{int(pin_id)}", headers=_headers(cid)
    )
    auth_token = payload.get("authToken")
    if not auth_token:
        return {"status": "pending"}

    account_name = _account_name(cid, auth_token)
    server_name, discovered_url, machine_id = _server_info(cid, auth_token)

    set_setting(db, "plex_token", auth_token)
    set_setting(db, "plex_account_name", account_name or "")
    set_setting(db, "plex_server_name", server_name or "")
    set_setting(db, "plex_machine_id", machine_id or "")
    if discovered_url:
        set_setting(db, "plex_server_url", discovered_url)
    set_setting(db, "plex_pending_pin", None)
    set_setting(db, "plex_last_status", "Plex account linked")
    set_setting(db, "plex_last_at", datetime.utcnow().isoformat(timespec="seconds"))

    return {
        "status": "linked",
        "account_name": account_name,
        "server_name": server_name,
        "server_url": server_url(db),
    }


def unlink(db: Session) -> None:
    """Forget the account; keep the client identifier for the next link."""
    for key in (
        "plex_token",
        "plex_account_name",
        "plex_server_name",
        "plex_machine_id",
        "plex_server_url",
        "plex_pending_pin",
    ):
        set_setting(db, key, None)
    set_setting(db, "plex_last_status", "Plex account unlinked")
    set_setting(db, "plex_last_at", datetime.utcnow().isoformat(timespec="seconds"))


def _account_name(cid: str, auth_token: str) -> str:
    try:
        payload = _request_json(
            f"{PLEX_TV_API}/user", headers=_headers(cid, auth_token)
        )
    except Exception:
        return ""
    for key in ("username", "title", "email"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _server_info(cid: str, auth_token: str) -> tuple[str, str, str]:
    """Find the first server this account can see and a usable URL for it."""
    try:
        payload = _request_json(
            f"{PLEX_TV_API}/resources?includeHttps=1",
            headers=_headers(cid, auth_token),
        )
    except Exception:
        return "", "", ""

    resources = payload if isinstance(payload, list) else []
    for resource in resources:
        if not isinstance(resource, dict):
            continue
        provides = str(resource.get("provides") or "")
        if "server" not in provides:
            continue
        name = str(resource.get("name") or "")
        machine_id = str(resource.get("clientIdentifier") or "")
        return name, _best_connection_url(resource), machine_id
    return "", "", ""


def _best_connection_url(resource: dict) -> str:
    connections = resource.get("connections")
    if not isinstance(connections, list):
        return ""
    ranked: list[tuple[int, str]] = []
    for connection in connections:
        if not isinstance(connection, dict):
            continue
        uri = str(connection.get("uri") or "").strip().rstrip("/")
        if not uri:
            continue
        relay = bool(connection.get("relay"))
        local = bool(connection.get("local"))
        https = uri.startswith("https://")
        score = (0 if not relay else 2) + (0 if https else 1) + (0 if local else 1)
        ranked.append((score, uri))
    if not ranked:
        return ""
    ranked.sort(key=lambda item: (item[0], len(item[1])))
    return ranked[0][1]


# --- Paths ---------------------------------------------------------------


def translate_media_path(db: Session, path: str) -> str:
    """Translate a container path into the path Plex indexed.

    The media mount maps a host folder onto ``/media``; Plex sees the host
    folder. An explicit ``plex_media_root`` setting wins, then
    ``HOST_MEDIA_DIR`` (the same value docker-compose passes in).
    """
    normalized = os.path.abspath(path).replace("\\", "/")
    plex_root = get_setting(db, "plex_media_root", "")
    if not isinstance(plex_root, str) or not plex_root.strip():
        plex_root = (os.getenv("HOST_MEDIA_DIR", "") or "").strip()
    if not plex_root:
        return normalized
    plex_root = plex_root.strip().rstrip("/")
    if normalized == CONTAINER_MEDIA_ROOT:
        return plex_root
    prefix = f"{CONTAINER_MEDIA_ROOT}/"
    if normalized.startswith(prefix):
        return f"{plex_root}/{normalized[len(prefix):]}"
    return normalized


def _pairs(container) -> list:
    """Plex JSON sometimes wraps a single entry in an object, not a list."""
    if isinstance(container, list):
        return container
    if isinstance(container, dict):
        return [container]
    return []


def list_sections(db: Session) -> list[dict]:
    """Every library section on the linked server, with its folders."""
    auth_token = token(db)
    base = server_url(db)
    if not auth_token or not base:
        raise RuntimeError("Plex is not linked.")

    payload = _request_json(
        f"{base}/library/sections?X-Plex-Token={urllib.parse.quote(auth_token)}",
        headers=_headers(client_id(db)),
    )
    container = payload.get("MediaContainer") if isinstance(payload, dict) else None
    directories = (container or {}).get("Directory") if isinstance(container, dict) else None
    sections = []
    for directory in _pairs(directories):
        key = directory.get("key")
        if key is None:
            continue
        locations = [
            str(item.get("path")).rstrip("/")
            for item in _pairs(directory.get("Location"))
            if isinstance(item, dict) and item.get("path")
        ]
        sections.append(
            {
                "key": str(key),
                "title": str(directory.get("title") or ""),
                "type": str(directory.get("type") or ""),
                "locations": locations,
            }
        )
    return sections


def _section_contains(section: dict, path: str) -> bool:
    for location in section.get("locations") or []:
        if not location:
            continue
        if path == location or path.startswith(location + "/"):
            return True
    return False


def _scan(
    db: Session, path: Optional[str], section_keys: list[str]
) -> tuple[int, list[str]]:
    """Ask Plex to rescan one folder (or whole sections when path is None)."""
    auth_token = token(db)
    base = server_url(db)
    refreshed = 0
    failures: list[str] = []
    for key in section_keys:
        url = (
            f"{base}/library/sections/{urllib.parse.quote(key)}/refresh"
            "?force=1"
        )
        if path:
            # Escape the whole path, slashes included, exactly as Sonarr and
            # Curatarr send it to Plex.
            url += f"&path={urllib.parse.quote(path, safe='')}"
        url += f"&X-Plex-Token={urllib.parse.quote(auth_token)}"
        try:
            _request_json(url, method="POST")
            refreshed += 1
        except Exception as exc:  # network and HTTP errors are both reported
            failures.append(f"section {key}: {exc}")
    return refreshed, failures


def _record_status(db: Session, status: str) -> str:
    """Store a short, user-visible result without ever raising."""
    try:
        set_setting(db, "plex_last_status", status[:400])
        set_setting(db, "plex_last_at", datetime.utcnow().isoformat(timespec="seconds"))
    except Exception:
        logger.warning("Could not record the Plex refresh status", exc_info=True)
    return status


def refresh_media_paths(db: Session, paths: list[str]) -> str:
    """Rescan the Plex folders that hold ``paths``; never raises.

    Returns a one-line status for the split job. With no matching section the
    TV sections are rescanned instead, so a finished split is never silently
    left out of Plex.
    """
    if not is_linked(db):
        return ""

    translated: list[str] = []
    for path in paths:
        if not path:
            continue
        value = translate_media_path(db, path)
        if value not in translated:
            translated.append(value)

    # No path means "rescan whatever shows the library": handled by the
    # no-section-match fallback below.
    try:
        sections = list_sections(db)
    except Exception as exc:
        return _record_status(db, f"Plex unreachable: {exc}")

    refreshed = 0
    failures: list[str] = []
    seen: set[tuple[str, str]] = set()
    for path in translated:
        for section in sections:
            if not _section_contains(section, path):
                continue
            marker = (section["key"], path)
            if marker in seen:
                continue
            seen.add(marker)
            count, errors = _scan(db, path, [section["key"]])
            refreshed += count
            failures.extend(errors)

    if refreshed == 0 and not failures:
        tv_sections = [s for s in sections if s["type"] == "show"] or sections
        refreshed, failures = _scan(db, None, [s["key"] for s in tv_sections])
        if refreshed:
            return _record_status(
                db, f"Plex rescanned {refreshed} section(s) (no folder match)"
            )

    if refreshed == 0:
        detail = f" ({'; '.join(failures[:2])})" if failures else ""
        return _record_status(db, f"Plex refused the scan{detail}")

    status = f"Plex rescanned {refreshed} folder(s)"
    if failures:
        status += f"; {len(failures)} failed"
    return _record_status(db, status)
