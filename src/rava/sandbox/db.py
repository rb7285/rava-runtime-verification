"""SQLite connection helpers for the local synthetic sandbox.

Importing this module does not create directories, open a connection, or
initialize schema. Call `initialize_sandbox` explicitly.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from rava.sandbox.models import SCHEMA_STATEMENTS

_REQUIRED_TABLE = "customers"


def project_root() -> Path:
    """Return the repository root (parent of `src/`)."""
    return Path(__file__).resolve().parents[3]


def default_db_path() -> Path:
    """Configured default location. Does not create the file."""
    return project_root() / "data" / "sandbox.db"


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    """Normalize a sandbox path without creating it."""
    if db_path is None:
        return default_db_path()
    return Path(db_path)


def initialize_sandbox(db_path: str | Path | None = None) -> Path:
    """Create parent directories, the SQLite file, and schema if missing.

    Does not seed rows. Safe to call more than once.
    """
    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
        conn.commit()
    finally:
        conn.close()
    return path


def schema_is_initialized(db_path: str | Path) -> bool:
    """Return True when the sandbox file exists and has the customers table."""
    path = Path(db_path)
    if not path.is_file():
        return False
    conn = sqlite3.connect(path)
    try:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (_REQUIRED_TABLE,),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


@contextmanager
def sandbox_connection(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Open an existing initialized sandbox. Does not create or reset it."""
    path = Path(db_path)
    if not schema_is_initialized(path):
        raise FileNotFoundError(
            f"Sandbox is not initialized at {path}. Call initialize_sandbox first."
        )
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, object]]:
    """Convert sqlite3.Row values to plain dictionaries."""
    return [dict(row) for row in rows]
