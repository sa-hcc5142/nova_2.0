from concurrent.futures import TimeoutError as FutureTimeout
from subprocess import CompletedProcess, TimeoutExpired

from backend import scanner


def test_scan_reports_requested_tools_in_stable_order(monkeypatch):
    monkeypatch.setattr(scanner.shutil, "which", lambda name: "C:/tools/" + name)
    monkeypatch.setattr(scanner, "_python_versions", lambda: scanner.LanguageResult("python", "Python", "installed", "Python 3.13.0"))
    monkeypatch.setattr(scanner, "_run", lambda args, timeout=4: CompletedProcess(args, 0, stdout="v1.2.3\n", stderr=""))

    results = scanner.scan_languages()

    assert [result["id"] for result in results] == ["python", "node", "java", "gcc", "g++", "go", "rustc", "dotnet", "git"]
    assert all(result["status"] == "installed" for result in results)


def test_missing_tool_is_reported_not_installed(monkeypatch):
    monkeypatch.setattr(scanner.shutil, "which", lambda name: None)

    result = scanner._probe("Java", "java", ["-version"])

    assert result.status == "not_installed"
    assert result.version is None


def test_one_failed_probe_does_not_break_other_results(monkeypatch):
    monkeypatch.setattr(scanner.shutil, "which", lambda name: "C:/tools/" + name)
    monkeypatch.setattr(scanner, "_python_versions", lambda: scanner.LanguageResult("python", "Python", "installed", "Python 3.13.0"))
    monkeypatch.setattr(scanner, "_run", lambda args, timeout=4: (_ for _ in ()).throw(OSError("simulated missing launcher")) if args[0].endswith("java") else CompletedProcess(args, 0, stdout="version 1\n", stderr=""))

    results = scanner.scan_languages()

    assert results[2]["status"] == "error"
    assert results[2]["name"] == "Java"
    assert results[1]["status"] == "installed"
    assert results[8]["status"] == "installed"


def test_probe_timeout_is_a_clear_error(monkeypatch):
    monkeypatch.setattr(scanner.shutil, "which", lambda name: "C:/tools/" + name)
    monkeypatch.setattr(scanner, "_run", lambda args, timeout=4: (_ for _ in ()).throw(TimeoutExpired(args, timeout)))

    result = scanner._probe("Node.js", "node", ["--version"])

    assert result.status == "error"
    assert result.detail == "Version check timed out."


def test_scanner_future_timeout_is_isolated(monkeypatch):
    class StuckFuture:
        def result(self, timeout=None):
            raise FutureTimeout()

    class FakePool:
        def __init__(self, max_workers):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def submit(self, check):
            return StuckFuture()

    monkeypatch.setattr(scanner, "ThreadPoolExecutor", FakePool)

    results = scanner.scan_languages()

    assert len(results) == 9
    assert all(result["status"] == "error" for result in results)
