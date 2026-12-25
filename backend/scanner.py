from __future__ import annotations

import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from typing import Callable


@dataclass
class LanguageResult:
    id: str
    name: str
    status: str
    version: str | None = None
    detail: str | None = None


TIMEOUT_SECONDS = 4


def _run(args: list[str], timeout: int = TIMEOUT_SECONDS) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        shell=False,
    )


def _first_line(result: subprocess.CompletedProcess[str]) -> str:
    output = result.stdout.strip() or result.stderr.strip()
    return output.splitlines()[0].strip() if output else ""


def _probe(name: str, executable: str, args: list[str], pattern: str | None = None) -> LanguageResult:
    path = shutil.which(executable)
    if not path:
        return LanguageResult(executable, name, "not_installed")
    try:
        result = _run([path, *args])
        if result.returncode != 0:
            return LanguageResult(executable, name, "error", detail=f"Check exited with code {result.returncode}.")
        output = _first_line(result)
        if pattern:
            match = re.search(pattern, output, re.IGNORECASE)
            output = match.group(0) if match else output
        return LanguageResult(executable, name, "installed", output or "Version detected", path)
    except subprocess.TimeoutExpired:
        return LanguageResult(executable, name, "error", detail="Version check timed out.")
    except OSError as exc:
        return LanguageResult(executable, name, "error", detail=f"Could not run version check: {exc}")


def _python_versions() -> LanguageResult:
    launcher = shutil.which("py")
    versions: list[str] = []
    locations: list[str] = []
    if launcher:
        try:
            listing = _run([launcher, "-0p"])
            if listing.returncode == 0:
                for line in listing.stdout.splitlines():
                    match = re.search(r"-V:(\S+).*?(?:\s{2,})(.+)$", line.strip())
                    if not match:
                        continue
                    version_label, location = match.groups()
                    version = version_label.removesuffix("*")
                    try:
                        checked = _run([launcher, f"-{version}", "--version"])
                        if checked.returncode == 0:
                            versions.append(_first_line(checked))
                            locations.append(location.strip())
                    except (subprocess.TimeoutExpired, OSError):
                        continue
        except (subprocess.TimeoutExpired, OSError):
            pass
    if versions:
        return LanguageResult("python", "Python", "installed", ", ".join(versions), "; ".join(locations))

    path = shutil.which("python") or shutil.which("python3")
    if not path:
        return LanguageResult("python", "Python", "not_installed")
    try:
        result = _run([path, "--version"])
        if result.returncode == 0:
            return LanguageResult("python", "Python", "installed", _first_line(result), path)
        return LanguageResult("python", "Python", "error", detail=f"Check exited with code {result.returncode}.")
    except subprocess.TimeoutExpired:
        return LanguageResult("python", "Python", "error", detail="Version check timed out.")
    except OSError as exc:
        return LanguageResult("python", "Python", "error", detail=f"Could not run version check: {exc}")


def scan_languages() -> list[dict[str, str | None]]:
    checks: list[tuple[Callable[[], LanguageResult], str, str]] = [
        (_python_versions, "python", "Python"),
        (lambda: _probe("Node.js", "node", ["--version"]), "node", "Node.js"),
        (lambda: _probe("Java", "java", ["-version"], r'\d+(?:\.\d+)+(?:_\d+)?'), "java", "Java"),
        (lambda: _probe("GCC", "gcc", ["--version"]), "gcc", "GCC"),
        (lambda: _probe("G++", "g++", ["--version"]), "g++", "G++"),
        (lambda: _probe("Go", "go", ["version"]), "go", "Go"),
        (lambda: _probe("Rust", "rustc", ["--version"]), "rustc", "Rust"),
        (lambda: _probe(".NET", "dotnet", ["--version"]), "dotnet", ".NET"),
        (lambda: _probe("Git", "git", ["--version"]), "git", "Git"),
    ]
    results: dict[str, LanguageResult] = {}
    with ThreadPoolExecutor(max_workers=len(checks)) as pool:
        futures = {pool.submit(check): (key, name) for check, key, name in checks}
        for future, (key, name) in futures.items():
            try:
                results[key] = future.result(timeout=TIMEOUT_SECONDS * 3)
            except Exception as exc:
                results[key] = LanguageResult(key, name, "error", detail=f"Check failed: {exc}")
    return [asdict(results[key]) for _, key, _ in checks]
