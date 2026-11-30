"""Resolved split output folder for the settings page."""
import os

import pytest
from fastapi.testclient import TestClient

import conftest

APP = conftest.APP


@pytest.fixture()
def client():
    with TestClient(APP) as test_client:
        yield test_client


def test_paths_reports_env_output_folder(client):
    client.put("/api/v1/settings/output_folder", json={"value": ""})
    body = client.get("/api/v1/settings/paths").json()
    assert body["output_folder"] == os.path.abspath(os.environ["OUTPUT_DIR"])
    assert body["output_folder_source"] == "env"
    assert body["output_folder_exists"] is True


def test_output_folder_setting_overrides_and_clears(client, tmp_path):
    target = tmp_path / "splits"
    response = client.put(
        "/api/v1/settings/output_folder", json={"value": str(target)}
    )
    assert response.status_code == 200, response.text
    assert response.json()["output_folder"]["value"] == str(target)
    assert target.is_dir()

    body = client.get("/api/v1/settings/paths").json()
    assert body["output_folder"] == str(target)
    assert body["output_folder_source"] == "setting"
    assert body["output_folder_exists"] is True

    cleared = client.put("/api/v1/settings/output_folder", json={"value": ""})
    assert cleared.status_code == 200, cleared.text
    body = client.get("/api/v1/settings/paths").json()
    assert body["output_folder_source"] == "env"
