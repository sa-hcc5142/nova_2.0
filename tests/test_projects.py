from pathlib import Path

from fastapi.testclient import TestClient

from backend import main, notes, projects


def _project_folder(tmp_path: Path, name: str = "sample-project") -> Path:
    folder = tmp_path / name
    folder.mkdir()
    return folder


def test_import_matching_records_distribution_names_and_relative_paths(tmp_path, monkeypatch):
    folder = _project_folder(tmp_path)
    (folder / "src").mkdir()
    (folder / "src" / "app.py").write_text("import PIL.Image\nfrom yaml import safe_load\n", encoding="utf-8")
    project = {"name": folder.name, "path": str(folder)}
    monkeypatch.setattr(
        projects.metadata,
        "packages_distributions",
        lambda: {"PIL": ["Pillow"], "yaml": ["PyYAML"]},
    )

    scanned = projects.scan_project(project, projects.metadata.packages_distributions())

    assert scanned["used"] == {
        "pillow": {"files": 1, "paths": ["src/app.py"]},
        "pyyaml": {"files": 1, "paths": ["src/app.py"]},
    }


def test_scanner_skips_excluded_directories_and_ignores_syntax_error(tmp_path):
    folder = _project_folder(tmp_path)
    for directory in ("node_modules", "venv", ".venv", "site-packages", ".git", "dist", "build"):
        excluded = folder / directory
        excluded.mkdir()
        (excluded / "ignored.py").write_text("import hidden_package\n", encoding="utf-8")
    (folder / "broken.py").write_text("import visible_package\nif :\n", encoding="utf-8")
    (folder / "valid.py").write_text("import visible_package\n", encoding="utf-8")

    scanned = projects.scan_project(
        {"name": folder.name, "path": str(folder)},
        {"hidden_package": ["hidden-dist"], "visible_package": ["visible-dist"]},
    )

    assert scanned["used"] == {"visible-dist": {"files": 1, "paths": ["valid.py"]}}
    assert scanned["scanned_files"] == 2


def test_missing_saved_folder_is_reported(tmp_path):
    missing = tmp_path / "removed-project"
    scanned = projects.scan_project(
        {"name": missing.name, "path": str(missing)},
        {},
    )
    assert scanned["warnings"] == ["Project folder does not exist"]


def test_project_paths_are_validated_and_persisted_in_sqlite(tmp_path, monkeypatch):
    db_path = tmp_path / "projects.db"
    monkeypatch.setattr(notes, "DEFAULT_DB_PATH", db_path)
    folder = _project_folder(tmp_path)

    assert projects.add_project(folder) == {"name": folder.name, "path": str(folder)}
    assert projects.get_projects() == [{"name": folder.name, "path": str(folder)}]
    assert projects.delete_project(folder)
    assert projects.get_projects() == []
    for invalid in ("relative/path", tmp_path / "missing"):
        try:
            projects.add_project(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid project path was accepted")


def test_project_suggestions_precede_requirement_and_existing_rules(tmp_path, monkeypatch):
    db_path = tmp_path / "suggestions.db"
    monkeypatch.setattr(notes, "DEFAULT_DB_PATH", db_path)
    folder = _project_folder(tmp_path)
    (folder / "app.py").write_text("import alpha\n", encoding="utf-8")
    (folder / "requirements.txt").write_text("beta>=1\n", encoding="utf-8")
    monkeypatch.setattr(projects.metadata, "packages_distributions", lambda: {"alpha": ["alpha-dist"]})
    monkeypatch.setattr(main, "scan_pip_packages", lambda: [
        {"name": "alpha-dist", "manager": "pip", "environment": "global", "required_by": ["parent"]},
        {"name": "beta", "manager": "pip", "environment": "global", "required_by": []},
        {"name": "parent", "manager": "pip", "environment": "global", "required_by": [], "description": "tooling"},
    ])
    monkeypatch.setattr(main, "scan_npm_packages", lambda: [])
    projects.add_project(folder)

    by_name = {item["name"]: item for item in main.packages()["packages"]}

    assert by_name["alpha-dist"]["used_in"] == [{"name": folder.name, "files": 1, "paths": ["app.py"]}]
    assert by_name["alpha-dist"]["suggestion"] == {
        "text": f"Used in {folder.name} (1 files)",
        "evidence": folder.name,
        "confidence": "High",
    }
    assert by_name["beta"]["suggestion"] == {
        "text": f"Listed in {folder.name}",
        "evidence": folder.name,
        "confidence": "High",
    }
    assert by_name["parent"]["suggestion"]["text"] == "Usually used for: tooling"


def test_projects_endpoint_reports_missing_imports_and_scan_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(notes, "DEFAULT_DB_PATH", tmp_path / "projects-api.db")
    folder = _project_folder(tmp_path)
    (folder / "local_module.py").write_text("VALUE = 1\n", encoding="utf-8")
    (folder / "app.py").write_text(
        "import sys\nimport local_module\nimport absent_import_name\nimport global_package_module\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(main, "scan_pip_packages", lambda: [
        {
            "name": "global-package",
            "manager": "pip",
            "environment": "global",
            "_import_names": ["global_package_module"],
        },
    ])
    projects.add_project(folder)

    with TestClient(main.app, base_url="http://localhost") as client:
        project = client.get("/api/projects").json()["projects"][0]

    assert project == {
        "name": folder.name,
        "path": str(folder),
        "python_files_read": 2,
        "warnings": [],
        "missing_imports": ["absent_import_name"],
    }


def test_projects_endpoints_require_local_token_for_mutations(tmp_path, monkeypatch):
    monkeypatch.setattr(notes, "DEFAULT_DB_PATH", tmp_path / "api.db")
    folder = _project_folder(tmp_path)
    with TestClient(main.app, base_url="http://localhost") as client:
        assert client.get("/api/projects").json()["projects"] == []
        assert client.post("/api/projects", json={"path": str(folder)}).status_code == 403
        token = client.get("/api/session").json()["token"]
        headers = {"X-DevShelf-Token": token, "Origin": "http://localhost:5173"}
        saved = client.post("/api/projects", json={"path": str(folder)}, headers=headers)
        assert saved.status_code == 200
        assert saved.json()["project"] == {"name": folder.name, "path": str(folder)}
        deleted = client.request("DELETE", "/api/projects", json={"path": str(folder)}, headers=headers)
        assert deleted.status_code == 200
        assert deleted.json() == {"deleted": True}
