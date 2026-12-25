import json
import urllib.error
from subprocess import CompletedProcess

import pytest
from fastapi.testclient import TestClient

from backend import installer, main


@pytest.fixture
def client():
    with TestClient(main.app, base_url="http://localhost") as test_client:
        yield test_client


def _headers(client):
    token = client.get("/api/session").json()["token"]
    return {"X-DevShelf-Token": token, "Origin": "http://localhost:5173"}


def _mock_success(monkeypatch, *, report=None, installed=None, requires_python=None):
    monkeypatch.setattr(installer, "list_environments", lambda: ["C:/Python/python.exe", "C:/Python311/python.exe"])
    monkeypatch.setattr(installer, "_pypi_metadata", lambda name: {
        "description": "Useful package",
        "latest_version": "2.0",
        "link": f"https://pypi.org/project/{name}/",
        "requires_python": requires_python,
    })
    monkeypatch.setattr(installer, "_read_environment", lambda path: {
        "python_version": "3.13.7",
        "installed": installed or [{"name": "already-there", "version": "1.0"}],
    })
    monkeypatch.setattr(installer, "_pip_report", lambda path, name: report or {
        "install": [{"metadata": {"name": "sample-package", "version": "2.0"}}]
    })


def test_environments_returns_scanned_python_interpreters(client, monkeypatch):
    monkeypatch.setattr(installer, "list_environments", lambda: ["C:/Python/python.exe", "C:/Python311/python.exe"])

    response = client.get("/api/environments")

    assert response.status_code == 200
    assert response.json() == {"environments": ["C:/Python/python.exe", "C:/Python311/python.exe"]}


def test_check_uses_selected_scanned_environment(client, monkeypatch):
    _mock_success(monkeypatch)
    report_paths = []
    monkeypatch.setattr(installer, "_pip_report", lambda path, name: report_paths.append(path) or {
        "install": [{"metadata": {"name": "sample-package", "version": "2.0"}}]
    })

    response = client.post(
        "/api/check",
        json={"name": "sample-package", "environment": "C:/Python311/python.exe"},
        headers=_headers(client),
    )

    assert response.status_code == 200
    assert response.json()["environment"] == "C:/Python311/python.exe"
    assert report_paths == ["C:/Python311/python.exe"]


def test_check_returns_metadata_exact_additions_and_caches_result(client, monkeypatch):
    _mock_success(monkeypatch, report={"install": [
        {"metadata": {"name": "sample-package", "version": "2.0"}},
        {"metadata": {"name": "new-dependency", "version": "4.5"}},
    ]})
    response = client.post("/api/check", json={"name": "sample-package"}, headers=_headers(client))

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "Looks compatible"
    assert body["latest_version"] == "2.0"
    assert body["description"] == "Useful package"
    assert body["link"] == "https://pypi.org/project/sample-package/"
    assert body["requires_python"] is None
    assert body["environment"] == "C:/Python/python.exe"
    assert body["added"] == [
        {"name": "sample-package", "version": "2.0"},
        {"name": "new-dependency", "version": "4.5"},
    ]
    assert body["changed"] == []
    assert installer.get_check(body["check_id"])["status"] == "Looks compatible"


def test_check_reports_installed_package_version_changes(client, monkeypatch):
    _mock_success(
        monkeypatch,
        installed=[{"name": "Some_Lib", "version": "1.2"}],
        report={"install": [{"metadata": {"name": "some-lib", "version": "2.0"}}]},
    )
    response = client.post("/api/check", json={"name": "sample-package"}, headers=_headers(client))
    assert response.status_code == 200
    assert response.json()["status"] == "Check these changes"
    assert response.json()["changed"] == [{"name": "some-lib", "old_version": "1.2", "new_version": "2.0"}]


def test_check_marks_python_requirement_mismatch_not_compatible(client, monkeypatch):
    _mock_success(monkeypatch, requires_python=">=3.14")
    response = client.post("/api/check", json={"name": "sample-package"}, headers=_headers(client))
    assert response.status_code == 200
    assert response.json()["status"] == "Not compatible"
    assert "Python >=3.14" in response.json()["message"]


def test_check_marks_no_wheel_not_compatible(client, monkeypatch):
    _mock_success(monkeypatch)

    def no_wheel(path, name):
        raise installer.NoPrebuiltVersion("No matching distribution found")

    monkeypatch.setattr(installer, "_pip_report", no_wheel)
    response = client.post("/api/check", json={"name": "sample-package"}, headers=_headers(client))
    assert response.status_code == 200
    assert response.json()["status"] == "Not compatible"
    assert "prebuilt" in response.json()["message"]


def test_check_reports_missing_pypi_package(client, monkeypatch):
    monkeypatch.setattr(installer, "list_environments", lambda: ["C:/Python/python.exe"])

    def missing(name):
        raise urllib.error.HTTPError("https://pypi.org", 404, "Not Found", {}, None)

    monkeypatch.setattr(installer, "_pypi_metadata", missing)
    response = client.post("/api/check", json={"name": "not-real"}, headers=_headers(client))
    assert response.status_code == 200
    assert response.json()["status"] == "Could not check"
    assert "not found on PyPI" in response.json()["message"]


def test_check_rejects_unsafe_names_and_unscanned_environment(client, monkeypatch):
    monkeypatch.setattr(installer, "list_environments", lambda: ["C:/Python/python.exe"])
    headers = _headers(client)
    for name in ("-unsafe", "https://example.test", "../thing", "two words", "pkg;whoami", "pkg&x"):
        response = client.post("/api/check", json={"name": name}, headers=headers)
        assert response.status_code == 422

    response = client.post(
        "/api/check",
        json={"name": "safe-name", "environment": "C:/unscanned/python.exe"},
        headers=headers,
    )
    assert response.status_code == 422


def test_check_requires_existing_local_session_guards(client, monkeypatch):
    _mock_success(monkeypatch)
    payload = {"name": "sample-package"}
    assert client.post("/api/check", json=payload).status_code == 403
    token = _headers(client)["X-DevShelf-Token"]
    assert client.post(
        "/api/check",
        json=payload,
        headers={"X-DevShelf-Token": token, "Origin": "https://evil.example"},
    ).status_code == 403


def test_pip_report_uses_dry_run_argument_list_and_shell_false(monkeypatch):
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        return CompletedProcess(args, 0, stdout=json.dumps({"install": []}), stderr="")

    monkeypatch.setattr(installer.subprocess, "run", fake_run)
    installer._pip_report("C:/Python/python.exe", "safe-name")

    args, kwargs = calls[0]
    assert args == [
        "C:/Python/python.exe", "-m", "pip", "install", "--dry-run", "--quiet", "--report", "-",
        "--only-binary=:all:", "safe-name",
    ]
    assert kwargs["shell"] is False
    assert kwargs["timeout"] == 90


def test_cached_check_expires_after_ten_minutes(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(installer.time, "monotonic", lambda: now[0])
    cached = installer._cache_result({"status": "Could not check"})
    assert installer.get_check(cached["check_id"]) == {"status": "Could not check"}
    now[0] += 601
    assert installer.get_check(cached["check_id"]) is None
