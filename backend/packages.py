from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from typing import Any


TIMEOUT_SECONDS = 20

_METADATA_SCRIPT = r'''
import importlib.metadata as metadata
import json
import re


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def docs_url(distribution):
    direct = distribution.metadata.get("Documentation")
    if direct:
        return direct
    for value in distribution.metadata.get_all("Project-URL") or []:
        label, separator, url = value.partition(",")
        if separator and "doc" in label.lower():
            return url.strip() or None
    return None


distributions = list(metadata.distributions())
import_names_by_distribution = {}
try:
    import_mapping = metadata.packages_distributions()
except Exception:
    import_mapping = {}
for import_name, distribution_names in import_mapping.items():
    for distribution_name in distribution_names:
        import_names_by_distribution.setdefault(normalize(distribution_name), []).append(import_name)
records = []
for distribution in distributions:
    name = distribution.metadata.get("Name")
    requirements = distribution.requires
    records.append({
        "name": name,
        "manager": "pip",
        "environment": "global",
        "version": distribution.version or None,
        "location": str(distribution.locate_file("")) if distribution.locate_file("") else None,
        "description": distribution.metadata.get("Summary"),
        "docs_url": docs_url(distribution),
        "requires": requirements,
        "required_by": [],
        "used_in": [],
        "_import_names": import_names_by_distribution.get(normalize(name), []) if name else [],
        "_normalized_name": normalize(name) if name else None,
    })

for record in records:
    requirements = record["requires"]
    if not isinstance(requirements, list):
        continue
    for requirement in requirements:
        requirement_text, _, marker = requirement.partition(";")
        if re.search(r"\bextra\b", marker, re.IGNORECASE):
            continue
        match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement_text)
        if not match:
            continue
        normalized = normalize(match.group(1))
        for candidate in records:
            if candidate["_normalized_name"] == normalized:
                requiring_name = record["name"]
                if requiring_name and requiring_name not in candidate["required_by"]:
                    candidate["required_by"].append(requiring_name)

for record in records:
    record.pop("_normalized_name", None)
print(json.dumps(records))
'''


def _is_project_venv(interpreter: str) -> bool:
    resolved = os.path.normcase(os.path.abspath(interpreter))
    parts = [part.lower() for part in re.split(r"[\\/]+", resolved)]
    return ".venv" in parts


def _launcher_interpreters(launcher: str) -> list[str]:
    result = subprocess.run(
        [launcher, "-0p"],
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
        check=False,
        shell=False,
    )
    if result.returncode != 0:
        return []

    interpreters: list[str] = []
    seen: set[str] = set()
    for line in result.stdout.splitlines():
        fields = line.strip().split(maxsplit=1)
        if len(fields) != 2:
            continue
        selector, location = fields
        if selector != "*" and not selector.startswith("-V:"):
            continue
        location = location.strip()
        if location.startswith("* "):
            location = location[2:].strip()
        if not location or _is_project_venv(location):
            continue
        key = os.path.normcase(os.path.abspath(location))
        if key not in seen:
            seen.add(key)
            interpreters.append(location)
    return interpreters


def _is_project_venv_path(path: str | None) -> bool:
    if not path:
        return False
    return _is_project_venv(path)


def scan_pip_packages() -> list[dict[str, Any]]:
    launcher = shutil.which("py")
    if not launcher:
        return []

    packages: list[dict[str, Any]] = []
    try:
        interpreters = _launcher_interpreters(launcher)
    except (OSError, subprocess.TimeoutExpired):
        return packages

    for interpreter in interpreters:
        try:
            result = subprocess.run(
                [interpreter, "-c", _METADATA_SCRIPT],
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECONDS,
                check=False,
                shell=False,
            )
            if result.returncode != 0:
                continue
            scanned = json.loads(result.stdout)
            if isinstance(scanned, list):
                packages.extend(
                    item for item in scanned
                    if isinstance(item, dict) and not _is_project_venv_path(item.get("location"))
                )
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
            continue
    return packages


def scan_npm_packages() -> list[dict[str, Any]]:
    npm = shutil.which("npm.cmd") or "npm.cmd"
    try:
        root_result = subprocess.run(
            [npm, "root", "-g"],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
            shell=False,
        )
        if root_result.returncode != 0:
            return []
        global_root = root_result.stdout.strip()
        if not global_root or not os.path.isdir(global_root) or _is_project_venv_path(global_root):
            return []

        result = subprocess.run(
            [npm, "ls", "-g", "--json", "--depth=0"],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
            shell=False,
        )
        if result.returncode not in (0, 1):
            return []
        data = json.loads(result.stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return []

    dependencies = data.get("dependencies", {}) if isinstance(data, dict) else {}
    if not isinstance(dependencies, dict):
        return []

    packages = []
    for name, details in dependencies.items():
        if not isinstance(details, dict):
            continue
        location = details.get("path") or os.path.join(global_root, name)
        if _is_project_venv_path(location):
            continue
        packages.append({
            "name": name,
            "manager": "npm",
            "environment": "global",
            "version": details.get("version"),
            "location": location,
            "description": None,
            "docs_url": None,
            "requires": list(details.get("dependencies", {}).keys()) if isinstance(details.get("dependencies"), dict) else [],
            "required_by": [],
            "used_in": [],
        })
    return packages
