import json
from subprocess import CompletedProcess

from backend import main, packages


def test_scan_pip_packages_returns_mocked_results_and_required_by(monkeypatch):
    package_data = [
        {"name": "child", "manager": "pip", "required_by": ["parent"], "location": "C:/Python/Lib/site-packages"},
        {"name": "project-only", "manager": "pip", "required_by": [], "location": "C:/dev/project/.venv/Lib/site-packages"},
    ]
    monkeypatch.setattr(packages.shutil, "which", lambda name: "C:/Python/py.exe")

    def fake_run(args, **kwargs):
        if args[1:] == ["-0p"]:
            return CompletedProcess(args, 0, stdout="* 3.13 C:/Python/python.exe\n", stderr="")
        return CompletedProcess(args, 0, stdout=json.dumps(package_data), stderr="")

    monkeypatch.setattr(packages.subprocess, "run", fake_run)

    results = packages.scan_pip_packages()

    assert len(results) == 1
    assert results[0]["name"] == "child"
    assert results[0]["required_by"] == ["parent"]


def test_metadata_script_reverses_normalized_requirements_and_ignores_optional_extra(monkeypatch, capsys):
    import importlib.metadata
    import types

    class Metadata(dict):
        def get_all(self, key):
            return []

    distributions = [
        types.SimpleNamespace(
            metadata=Metadata({"Name": "kiwisolver", "Summary": None, "Documentation": "https://example.test/kiwisolver"}),
            requires=None,
            version="1.4.7",
            locate_file=lambda path: "C:/Python/Lib/site-packages",
        ),
        types.SimpleNamespace(
            metadata=Metadata({"Name": "matplotlib", "Summary": None, "Documentation": None}),
            requires=["kiwisolver>=1.3.1", "pytest; extra == 'test'"],
            version="3.9.0",
            locate_file=lambda path: "C:/Python/Lib/site-packages",
        ),
        types.SimpleNamespace(
            metadata=Metadata({"Name": "Jinja2", "Summary": None, "Documentation": None}),
            requires=[],
            version="3.1.4",
            locate_file=lambda path: "C:/Python/Lib/site-packages",
        ),
    ]
    monkeypatch.setattr(importlib.metadata, "distributions", lambda: distributions)
    exec(packages._METADATA_SCRIPT, {"__name__": "__main__"})
    records = __import__("json").loads(capsys.readouterr().out)
    by_name = {record["name"]: record for record in records}
    assert by_name["kiwisolver"]["required_by"] == ["matplotlib"]
    assert by_name["Jinja2"]["required_by"] == []
    assert by_name["matplotlib"]["required_by"] == []


def test_scan_npm_packages_skips_missing_global_folder(monkeypatch):
    calls = []
    monkeypatch.setattr(packages.shutil, "which", lambda name: "C:/node/npm.cmd")

    def fake_run(args, **kwargs):
        calls.append(args)
        return CompletedProcess(args, 0, stdout="C:/missing/global/node_modules\n", stderr="")

    monkeypatch.setattr(packages.subprocess, "run", fake_run)
    monkeypatch.setattr(packages.os.path, "isdir", lambda path: False)

    assert packages.scan_npm_packages() == []
    assert len(calls) == 1
    assert calls[0][1:] == ["root", "-g"]


def test_packages_api_keeps_results_when_one_scanner_fails(monkeypatch):
    monkeypatch.setattr(main, "scan_pip_packages", lambda: [{"name": "pip-item"}])

    def fail_npm():
        raise OSError("npm unavailable")

    monkeypatch.setattr(main, "scan_npm_packages", fail_npm)

    assert main.packages() == {
        "packages": [{"name": "pip-item"}],
        "errors": [{"manager": "npm", "error": "npm unavailable"}],
    }
