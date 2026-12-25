from __future__ import annotations

import json
import re
import secrets
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from packaging.specifiers import SpecifierSet
from packaging.version import Version

from backend import packages

CHECK_TTL_SECONDS = 10 * 60
PIP_TIMEOUT_SECONDS = 90
PYPI_TIMEOUT_SECONDS = 10
_NAME_PATTERN = re.compile(r"\A[A-Za-z0-9](?:[A-Za-z0-9._-]{0,212}[A-Za-z0-9])?\Z")
_ENVIRONMENT_SCRIPT = (
    "import importlib.metadata as m, json, sys; "
    "print(json.dumps({'python_version': '.'.join(map(str, sys.version_info[:3])), "
    "'installed': [{'name': d.metadata.get('Name'), 'version': d.version} "
    "for d in m.distributions() if d.metadata.get('Name')]}))"
)
_CHECKS: dict[str, tuple[float, dict[str, Any]]] = {}


def valid_package_name(name: str) -> bool:
    return len(name) <= 214 and bool(_NAME_PATTERN.fullmatch(name))


def _normalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def list_environments() -> list[str]:
    launcher = shutil.which("py")
    if not launcher:
        return []
    try:
        return packages._launcher_interpreters(launcher)
    except (OSError, subprocess.TimeoutExpired):
        return []


def _pypi_metadata(name: str) -> dict[str, Any]:
    url = f"https://pypi.org/pypi/{urllib.parse.quote(name, safe='')}/json"
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=PYPI_TIMEOUT_SECONDS) as response:
        data = json.loads(response.read().decode("utf-8"))
    info = data.get("info") if isinstance(data, dict) else None
    if not isinstance(info, dict) or not info.get("version"):
        raise ValueError("PyPI returned incomplete package information")
    return {
        "description": info.get("summary") or info.get("description") or "No description is available.",
        "latest_version": info["version"],
        "link": info.get("package_url") or f"https://pypi.org/project/{urllib.parse.quote(name, safe='')}/",
        "requires_python": info.get("requires_python"),
    }


def _read_environment(interpreter: str) -> dict[str, Any]:
    result = subprocess.run(
        [interpreter, "-c", _ENVIRONMENT_SCRIPT],
        capture_output=True,
        text=True,
        timeout=PIP_TIMEOUT_SECONDS,
        check=False,
        shell=False,
    )
    if result.returncode != 0:
        raise RuntimeError("Could not read this Python environment")
    data = json.loads(result.stdout)
    if not isinstance(data, dict) or not isinstance(data.get("installed"), list):
        raise ValueError("Could not read installed package versions")
    return data


def _python_matches(requires_python: str | None, python_version: str) -> bool:
    if not requires_python:
        return True
    return Version(python_version) in SpecifierSet(requires_python)


def _pip_report(interpreter: str, name: str) -> dict[str, Any]:
    result = subprocess.run(
        [
            interpreter,
            "-m",
            "pip",
            "install",
            "--dry-run",
            "--quiet",
            "--report",
            "-",
            "--only-binary=:all:",
            name,
        ],
        capture_output=True,
        text=True,
        timeout=PIP_TIMEOUT_SECONDS,
        check=False,
        shell=False,
    )
    if result.returncode != 0:
        message = f"{result.stderr or result.stdout or 'pip could not resolve this package.'}".strip()
        lowered = message.lower()
        if any(text in lowered for text in ("no matching distribution", "no matching version", "could not find a version", "no wheels")):
            raise NoPrebuiltVersion(message)
        raise RuntimeError(message)
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError("pip returned an unreadable dry-run report") from error
    if not isinstance(report, dict) or not isinstance(report.get("install"), list):
        raise RuntimeError("pip returned an incomplete dry-run report")
    return report


class NoPrebuiltVersion(Exception):
    pass


def _cache_result(result: dict[str, Any]) -> dict[str, Any]:
    now = time.monotonic()
    for check_id, (expires, _) in list(_CHECKS.items()):
        if expires <= now:
            _CHECKS.pop(check_id, None)
    check_id = secrets.token_urlsafe(24)
    _CHECKS[check_id] = (now + CHECK_TTL_SECONDS, result)
    return {"check_id": check_id, **result}


def get_check(check_id: str) -> dict[str, Any] | None:
    cached = _CHECKS.get(check_id)
    if cached is None:
        return None
    expires, result = cached
    if expires <= time.monotonic():
        _CHECKS.pop(check_id, None)
        return None
    return result


def check_package(name: str, environment: str | None = None) -> dict[str, Any]:
    if not valid_package_name(name):
        raise ValueError("Enter a valid PyPI package name.")

    environments = list_environments()
    if not environments:
        return _cache_result({
            "status": "Could not check",
            "message": "No scanned global Python environments are available.",
            "package": name,
        })
    selected = environment or environments[0]
    if selected not in environments:
        raise ValueError("Choose one of the scanned global Python environments.")

    base: dict[str, Any] = {"package": name, "environment": selected}
    try:
        metadata = _pypi_metadata(name)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return _cache_result({
                **base,
                "status": "Could not check",
                "message": f"{name} was not found on PyPI. Check the package name and try again.",
            })
        return _cache_result({
            **base,
            "status": "Could not check",
            "message": "PyPI could not be reached. Check your internet connection and try again.",
        })
    except (urllib.error.URLError, TimeoutError, OSError):
        return _cache_result({
            **base,
            "status": "Could not check",
            "message": "PyPI could not be reached. Check your internet connection and try again.",
        })
    except (ValueError, json.JSONDecodeError):
        return _cache_result({
            **base,
            "status": "Could not check",
            "message": "PyPI returned information that could not be read.",
        })

    base.update(metadata)
    try:
        environment_info = _read_environment(selected)
        python_version = environment_info.get("python_version")
        if not isinstance(python_version, str):
            raise ValueError("Python version was not reported")
        base["python_version"] = python_version
        report = _pip_report(selected, name)
    except NoPrebuiltVersion:
        return _cache_result({
            **base,
            "status": "Not compatible",
            "message": "There is no prebuilt package version available for this Python environment.",
            "added": [],
            "changed": [],
        })
    except (OSError, subprocess.TimeoutExpired, RuntimeError, ValueError, json.JSONDecodeError, TypeError):
        return _cache_result({
            **base,
            "status": "Could not check",
            "message": "The package check could not be completed. Nothing was installed or changed.",
        })

    if not _python_matches(metadata.get("requires_python"), python_version):
        return _cache_result({
            **base,
            "status": "Not compatible",
            "message": f"This package requires Python {metadata['requires_python']}, but this environment uses Python {python_version}.",
            "added": [],
            "changed": [],
        })

    installed = {
        _normalize_name(item["name"]): item["version"]
        for item in environment_info["installed"]
        if isinstance(item, dict) and isinstance(item.get("name"), str) and isinstance(item.get("version"), str)
    }
    added: list[dict[str, str]] = []
    changed: list[dict[str, str]] = []
    for item in report["install"]:
        if not isinstance(item, dict):
            continue
        details = item.get("metadata", item)
        if not isinstance(details, dict) or not isinstance(details.get("name"), str) or not isinstance(details.get("version"), str):
            continue
        package_name = details["name"]
        version = details["version"]
        previous = installed.get(_normalize_name(package_name))
        if previous is None:
            added.append({"name": package_name, "version": version})
        elif previous != version:
            changed.append({"name": package_name, "old_version": previous, "new_version": version})

    if changed:
        status = "Check these changes"
        message = "This check would change installed packages. Review the old and new versions before proceeding."
    else:
        status = "Looks compatible"
        message = "pip found prebuilt package versions for this Python environment, and no installed packages would change."
    return _cache_result({
        **base,
        "status": status,
        "message": message,
        "added": added,
        "changed": changed,
    })
