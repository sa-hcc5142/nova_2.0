from __future__ import annotations

import ast
from importlib import metadata
import os
import re
import sqlite3
import sys
import time
import tomllib
from pathlib import Path
from typing import Any

from backend import notes


SKIPPED_DIRECTORIES = {"node_modules", "venv", ".venv", "site-packages", ".git", "dist", "build"}
MAX_FILE_SIZE = 1024 * 1024
MAX_FILES = 2000
MAX_SECONDS = 10


def _connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path if db_path is not None else notes.DEFAULT_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS projects (
            path TEXT PRIMARY KEY,
            name TEXT NOT NULL
        )
        """
    )
    return connection


def _validated_path(folder: str | Path) -> Path:
    candidate = Path(folder)
    if not candidate.is_absolute():
        raise ValueError("Project path must be an absolute folder path")
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise ValueError("Project folder does not exist") from error
    if not resolved.is_dir():
        raise ValueError("Project path must point to an existing folder")
    if resolved == Path(resolved.anchor):
        raise ValueError("A drive root cannot be saved as a project")
    return resolved


def add_project(folder: str | Path, db_path: str | Path | None = None) -> dict[str, str]:
    path = _validated_path(folder)
    project = {"name": path.name, "path": str(path)}
    with _connect(db_path) as connection:
        connection.execute(
            "INSERT INTO projects (path, name) VALUES (?, ?) ON CONFLICT(path) DO UPDATE SET name = excluded.name",
            (project["path"], project["name"]),
        )
    return project


def get_projects(db_path: str | Path | None = None) -> list[dict[str, str]]:
    with _connect(db_path) as connection:
        rows = connection.execute("SELECT name, path FROM projects ORDER BY name, path").fetchall()
    return [{"name": str(row["name"]), "path": str(row["path"])} for row in rows]


def delete_project(folder: str | Path, db_path: str | Path | None = None) -> bool:
    with _connect(db_path) as connection:
        cursor = connection.execute("DELETE FROM projects WHERE path = ?", (str(folder),))
    return cursor.rowcount > 0


def _normalize_distribution(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _requirement_name(requirement: str) -> str | None:
    line = requirement.strip()
    if not line or line.startswith(("#", "-")):
        return None
    line = line.split(";", 1)[0].strip()
    match = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)", line)
    return _normalize_distribution(match.group(1)) if match else None


def _pyproject_requirements(data: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    project = data.get("project", {})
    if isinstance(project, dict):
        for requirement in project.get("dependencies", []) or []:
            if isinstance(requirement, str) and (name := _requirement_name(requirement)):
                names.add(name)
        optional = project.get("optional-dependencies", {})
        if isinstance(optional, dict):
            for requirements in optional.values():
                if isinstance(requirements, list):
                    for requirement in requirements:
                        if isinstance(requirement, str) and (name := _requirement_name(requirement)):
                            names.add(name)
    poetry = data.get("tool", {}).get("poetry", {})
    if isinstance(poetry, dict):
        for section in (poetry.get("dependencies", {}), poetry.get("dev-dependencies", {})):
            if isinstance(section, dict):
                names.update(_normalize_distribution(name) for name in section if name.lower() != "python")
    return names


def _listed_requirements(path: Path) -> set[str]:
    try:
        content = path.read_text(encoding="utf-8")
        if path.name == "requirements.txt":
            return {name for line in content.splitlines() if (name := _requirement_name(line))}
        parsed = tomllib.loads(content)
        return _pyproject_requirements(parsed)
    except (OSError, UnicodeError, tomllib.TOMLDecodeError):
        return set()


def _import_names(path: Path) -> set[str]:
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, UnicodeError, SyntaxError, ValueError):
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".", 1)[0] for alias in node.names if alias.name)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".", 1)[0])
    return names


def scan_project(
    project: dict[str, str],
    package_by_import: dict[str, list[str]],
    *,
    max_files: int = MAX_FILES,
    max_seconds: float = MAX_SECONDS,
) -> dict[str, Any]:
    root = Path(project["path"])
    if not root.is_dir():
        return {
            "name": project["name"],
            "path": project["path"],
            "used": {},
            "listed": set(),
            "warnings": ["Project folder does not exist"],
            "scanned_files": 0,
            "python_files_read": 0,
            "missing_imports": [],
        }
    started = time.monotonic()
    scanned_files = 0
    python_files_read = 0
    imported_names: set[str] = set()
    local_module_names: set[str] = set()
    imported_files: dict[str, list[str]] = {}
    listed: set[str] = set()
    warnings: list[str] = []
    stop = False

    for current, directories, filenames in os.walk(root, topdown=True, followlinks=False):
        directories[:] = [
            directory for directory in directories
            if directory.lower() not in SKIPPED_DIRECTORIES
            and not (Path(current) / directory).is_symlink()
        ]
        for filename in filenames:
            candidate = Path(current) / filename
            if filename != "requirements.txt" and filename != "pyproject.toml" and candidate.suffix.lower() != ".py":
                continue
            if scanned_files >= max_files:
                warnings.append(f"Stopped after {max_files} files")
                stop = True
                break
            if time.monotonic() - started >= max_seconds:
                warnings.append(f"Stopped after {max_seconds:g} seconds")
                stop = True
                break
            scanned_files += 1
            try:
                if candidate.stat().st_size > MAX_FILE_SIZE:
                    continue
            except OSError:
                continue

            relative = candidate.relative_to(root).as_posix()
            if filename == "requirements.txt" or filename == "pyproject.toml":
                listed.update(_listed_requirements(candidate))
            elif candidate.suffix.lower() == ".py":
                python_files_read += 1
                parts = Path(relative).parts
                if filename != "__init__.py":
                    local_module_names.add(Path(filename).stem)
                if len(parts) > 1:
                    local_module_names.add(parts[0])
                names = _import_names(candidate)
                imported_names.update(names)
                for module in names:
                    for distribution in package_by_import.get(module, []):
                        key = _normalize_distribution(distribution)
                        imported_files.setdefault(key, []).append(relative)
        if stop:
            break

    used = {
        distribution: {"files": len(set(paths)), "paths": list(dict.fromkeys(paths))[:5]}
        for distribution, paths in imported_files.items()
    }
    missing_imports = sorted(
        name for name in imported_names
        if name not in sys.stdlib_module_names
        and name not in local_module_names
        and not package_by_import.get(name)
    )
    return {
        "name": project["name"],
        "path": project["path"],
        "used": used,
        "listed": listed,
        "warnings": warnings,
        "scanned_files": scanned_files,
        "python_files_read": python_files_read,
        "missing_imports": missing_imports,
    }


def package_import_mapping() -> dict[str, list[str]]:
    return metadata.packages_distributions()


def scan_projects(
    package_by_import: dict[str, list[str]] | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    mapping = package_by_import if package_by_import is not None else package_import_mapping()
    results = []
    for project in get_projects(db_path):
        results.append(scan_project(project, mapping))
    return results


def attach_project_usage(packages: list[dict[str, Any]], scans: list[dict[str, Any]]) -> None:
    by_distribution: dict[str, list[dict[str, Any]]] = {}
    for scan in scans:
        for distribution, usage in scan["used"].items():
            by_distribution.setdefault(distribution, []).append({
                "name": scan["name"],
                "files": usage["files"],
                "paths": usage["paths"],
            })
    listed_by_distribution: dict[str, list[str]] = {}
    for scan in scans:
        for distribution in scan["listed"]:
            listed_by_distribution.setdefault(distribution, []).append(scan["name"])
    for package in packages:
        if package.get("manager") != "pip":
            continue
        distribution = _normalize_distribution(str(package.get("name", "")))
        package["used_in"] = by_distribution.get(distribution, [])
        package["_listed_in"] = listed_by_distribution.get(distribution, [])
