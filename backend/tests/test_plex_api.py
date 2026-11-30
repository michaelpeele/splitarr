"""Plex link flow and path-scoped refresh, with the network stubbed out."""
import pytest

from test_api_flow import client  # noqa: F401  (pytest fixture)

SETTING_KEYS = [
    "plex_client_id",
    "plex_token",
    "plex_server_url",
    "plex_machine_id",
    "plex_account_name",
    "plex_server_name",
    "plex_pending_pin",
    "plex_last_status",
    "plex_last_at",
    "plex_media_root",
    "plex_refresh_on_split",
]


@pytest.fixture(autouse=True)
def clean_plex_settings():
    """A linked account must not leak into split tests (they would call Plex)."""
    from database import SessionLocal
    from models import Setting

    def clear():
        with SessionLocal() as db:
            db.query(Setting).filter(Setting.key.in_(SETTING_KEYS)).delete(
                synchronize_session=False
            )
            db.commit()

    clear()
    yield
    clear()


def _fake_plex(monkeypatch):
    import services.plex as plex

    calls: list[str] = []

    def fake_request(url, *, method="GET", headers=None, data=None, timeout=15):
        calls.append(url)
        if url.endswith("/pins?strong=true"):
            return {"id": 42, "code": "code-abc"}
        if "/pins/42" in url:
            return {"authToken": "token-123"}
        if url.endswith("/user"):
            return {"username": "michael"}
        if "/resources" in url:
            return [
                {
                    "name": "PlexHome",
                    "provides": "server",
                    "clientIdentifier": "machine-1",
                    "connections": [
                        {
                            "uri": "https://192-168-1-2.plex.direct:32400",
                            "local": True,
                            "relay": False,
                        }
                    ],
                }
            ]
        if "/library/sections" in url and "/refresh" not in url:
            return {
                "MediaContainer": {
                    "Directory": [
                        {
                            "key": "3",
                            "title": "TV Shows",
                            "type": "show",
                            "Location": [{"path": "/Volumes/data/TV"}],
                        }
                    ]
                }
            }
        if "/refresh" in url:
            return {}
        raise AssertionError(f"unexpected Plex call: {url}")

    monkeypatch.setattr(plex, "_request_json", fake_request)
    return calls


def test_oauth_start_and_poll_links_the_account(client, monkeypatch, tmp_path):
    _fake_plex(monkeypatch)
    monkeypatch.setenv("HOST_MEDIA_DIR", str(tmp_path / "media"))

    start = client.post("/api/v1/plex/oauth/start")
    assert start.status_code == 200, start.text
    body = start.json()
    assert body["pin_id"] == 42
    assert "app.plex.tv/auth#?" in body["auth_url"]
    assert "code=code-abc" in body["auth_url"]

    poll = client.get("/api/v1/plex/oauth/poll/42")
    assert poll.status_code == 200, poll.text
    assert poll.json()["status"] == "linked"
    assert poll.json()["account_name"] == "michael"

    status = client.get("/api/v1/plex/status").json()
    assert status["linked"] is True
    assert status["server_name"] == "PlexHome"
    assert status["server_url"] == "https://192-168-1-2.plex.direct:32400"
    assert "token" not in status


def test_pending_pin_reports_pending(client, monkeypatch):
    import services.plex as plex

    monkeypatch.setattr(
        plex, "_request_json", lambda url, **_kwargs: {"id": 7, "authToken": None}
    )
    resp = client.get("/api/v1/plex/oauth/poll/7")
    assert resp.status_code == 200
    assert resp.json()["status"] == "pending"
    assert client.get("/api/v1/plex/status").json()["linked"] is False


def test_refresh_translates_container_paths_and_scans_the_section(
    client, monkeypatch, tmp_path
):
    import services.plex as plex
    from database import SessionLocal

    calls = _fake_plex(monkeypatch)
    monkeypatch.setenv("HOST_MEDIA_DIR", "/Volumes/data")

    # Seed a linked account without running the OAuth flow.
    from services.settings_store import set_setting

    with SessionLocal() as db:
        set_setting(db, "plex_token", "token-123")
        set_setting(db, "plex_server_url", "http://plex.local:32400")

    with SessionLocal() as db:
        status = plex.refresh_media_paths(db, ["/media/TV/Curious George"])
        assert "rescanned 1 folder" in status, status

    refresh_calls = [url for url in calls if "/refresh" in url]
    assert refresh_calls, calls
    assert "path=%2FVolumes%2Fdata%2FTV%2FCurious%20George" in refresh_calls[0]
    assert "force=1" in refresh_calls[0]
    assert "/library/sections/3/refresh" in refresh_calls[0]

    status = client.get("/api/v1/plex/status").json()
    assert "rescanned 1 folder" in (status["last_status"] or "")


def test_unlink_forgets_the_token(client, monkeypatch):
    _fake_plex(monkeypatch)
    client.post("/api/v1/plex/oauth/start")
    client.get("/api/v1/plex/oauth/poll/42")
    assert client.get("/api/v1/plex/status").json()["linked"] is True

    resp = client.delete("/api/v1/plex/link")
    assert resp.status_code == 200
    assert resp.json()["linked"] is False
