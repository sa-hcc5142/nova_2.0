from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "devshelf.db"


def _connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path if db_path is not None else DEFAULT_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS notes (
            manager TEXT NOT NULL,
            environment TEXT NOT NULL,
            name TEXT NOT NULL,
            note TEXT NOT NULL CHECK(length(note) <= 500),
            PRIMARY KEY (manager, environment, name)
        )
        """
    )
    return connection


def get_note(manager: str, environment: str, name: str, db_path: str | Path | None = None) -> str | None:
    with _connect(db_path) as connection:
        row = connection.execute(
            "SELECT note FROM notes WHERE manager = ? AND environment = ? AND name = ?",
            (manager, environment, name),
        ).fetchone()
    return str(row["note"]) if row else None


def save_note(manager: str, environment: str, name: str, note: str, db_path: str | Path | None = None) -> None:
    if len(note) > 500:
        raise ValueError("Notes must be 500 characters or fewer")
    with _connect(db_path) as connection:
        connection.execute(
            """
            INSERT INTO notes (manager, environment, name, note)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(manager, environment, name)
            DO UPDATE SET note = excluded.note
            """,
            (manager, environment, name, note),
        )


def delete_note(manager: str, environment: str, name: str, db_path: str | Path | None = None) -> bool:
    with _connect(db_path) as connection:
        cursor = connection.execute(
            "DELETE FROM notes WHERE manager = ? AND environment = ? AND name = ?",
            (manager, environment, name),
        )
    return cursor.rowcount > 0


def attach_notes(packages: list[dict[str, Any]], db_path: str | Path | None = None) -> list[dict[str, Any]]:
    with _connect(db_path) as connection:
        rows = connection.execute(
            "SELECT manager, environment, name, note FROM notes"
        ).fetchall()
    saved = {(row["manager"], row["environment"], row["name"]): row["note"] for row in rows}
    for package in packages:
        if not all(package.get(field) for field in ("manager", "environment", "name")):
            continue
        key = (package["manager"], package["environment"], package["name"])
        package["note"] = saved.get(key)
        required_by = package.get("required_by") or []
        description = package.get("description")
        used_in = package.get("used_in") or []
        listed_in = package.get("_listed_in") or []
        if used_in:
            names = ", ".join(str(item["name"]) for item in used_in)
            file_count = sum(int(item["files"]) for item in used_in)
            package["suggestion"] = {
                "text": f"Used in {names} ({file_count} files)",
                "evidence": names,
                "confidence": "High",
            }
        elif listed_in:
            names = ", ".join(str(item) for item in listed_in)
            package["suggestion"] = {
                "text": f"Listed in {names}",
                "evidence": names,
                "confidence": "High",
            }
        elif required_by:
            names = ", ".join(str(item) for item in required_by)
            package["suggestion"] = {
                "text": f"Needed by {names}",
                "evidence": names,
                "confidence": "High",
            }
        elif description:
            package["suggestion"] = {
                "text": f"Usually used for: {description}",
                "evidence": description,
                "confidence": "Low",
            }
        else:
            package["suggestion"] = {
                "text": "No clue found. Add your own note.",
                "evidence": None,
                "confidence": None,
            }
    return packages
