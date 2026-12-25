import pytest
from fastapi.testclient import TestClient

from backend import main, notes


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(notes, "DEFAULT_DB_PATH", tmp_path / "devshelf.db")
    scanned = [{
        "name": "sample-package",
        "manager": "pip",
        "environment": "global",
        "description": "sample utilities",
        "required_by": ["sample-app", "another-app"],
    }]
    monkeypatch.setattr(main, "scan_pip_packages", lambda: list(scanned))
    monkeypatch.setattr(main, "scan_npm_packages", lambda: [])
    with TestClient(main.app, base_url="http://localhost") as test_client:
        test_client.scanned_packages = scanned
        yield test_client


def test_save_edit_delete_note_and_suggestion(client):
    token = client.get("/api/session").json()["token"]
    headers = {"X-DevShelf-Token": token, "Origin": "http://localhost:5173"}
    payload = {
        "manager": "pip",
        "environment": "global",
        "name": "sample-package",
        "note": "first thought",
    }

    saved = client.put("/api/notes", json=payload, headers=headers)
    assert saved.status_code == 200
    assert saved.json() == {"note": "first thought"}

    package = client.get("/api/packages").json()["packages"][0]
    assert package["note"] == "first thought"
    assert package["suggestion"] == {
        "text": "Needed by sample-app, another-app",
        "evidence": "sample-app, another-app",
        "confidence": "High",
    }

    payload["note"] = "edited thought"
    edited = client.put("/api/notes", json=payload, headers=headers)
    assert edited.status_code == 200
    assert client.get("/api/packages").json()["packages"][0]["note"] == "edited thought"

    deleted = client.request("DELETE", "/api/notes", json=payload, headers=headers)
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True}
    assert client.get("/api/packages").json()["packages"][0]["note"] is None


def test_note_survives_rescan(client):
    token = client.get("/api/session").json()["token"]
    headers = {"X-DevShelf-Token": token, "Origin": "http://localhost"}
    payload = {
        "manager": "pip",
        "environment": "global",
        "name": "sample-package",
        "note": "keep across rescans",
    }
    assert client.put("/api/notes", json=payload, headers=headers).status_code == 200

    client.scanned_packages[:] = [{
        "name": "sample-package",
        "manager": "pip",
        "environment": "global",
        "description": "small developer tools",
        "required_by": [],
    }]
    package = client.get("/api/packages").json()["packages"][0]
    assert package["note"] == "keep across rescans"
    assert package["suggestion"] == {
        "text": "Usually used for: small developer tools",
        "evidence": "small developer tools",
        "confidence": "Low",
    }

    client.scanned_packages[0]["description"] = None
    package = client.get("/api/packages").json()["packages"][0]
    assert package["suggestion"] == {
        "text": "No clue found. Add your own note.",
        "evidence": None,
        "confidence": None,
    }


def test_mutation_rejects_missing_token(client):
    response = client.put(
        "/api/notes",
        json={"manager": "pip", "environment": "global", "name": "sample-package", "note": "no token"},
        headers={"Origin": "http://localhost"},
    )
    assert response.status_code == 403


def test_mutation_rejects_wrong_origin(client):
    token = client.get("/api/session").json()["token"]
    response = client.put(
        "/api/notes",
        json={"manager": "pip", "environment": "global", "name": "sample-package", "note": "bad origin"},
        headers={"X-DevShelf-Token": token, "Origin": "https://evil.example"},
    )
    assert response.status_code == 403


def test_mutation_rejects_package_not_in_current_scan_and_oversized_note(client):
    token = client.get("/api/session").json()["token"]
    headers = {"X-DevShelf-Token": token, "Origin": "http://127.0.0.1"}
    absent = client.put(
        "/api/notes",
        json={"manager": "pip", "environment": "global", "name": "missing", "note": "note"},
        headers=headers,
    )
    assert absent.status_code == 404

    oversized = client.put(
        "/api/notes",
        json={"manager": "pip", "environment": "global", "name": "sample-package", "note": "x" * 501},
        headers=headers,
    )
    assert oversized.status_code == 422
