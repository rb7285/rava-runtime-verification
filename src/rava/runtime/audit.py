
"""Persistent audit storage for interactive RAVA runs."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


def initialize_audit_store(db_path: str | Path) -> None:
    """Create the audit table without modifying application data."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(path, timeout=10) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS rava_audit_log (
                trace_id TEXT PRIMARY KEY,
                recorded_at TEXT NOT NULL,
                goal TEXT NOT NULL,
                policy TEXT NOT NULL,
                proposed_tool TEXT,
                risk_score REAL,
                verification_level INTEGER,
                authorization_decision TEXT,
                execution_status TEXT NOT NULL,
                elapsed_ms REAL,
                error_code TEXT,
                trace_json TEXT NOT NULL
            )
            """
        )


def record_audit_event(
    db_path: str | Path,
    *,
    goal: str,
    policy: str,
    trace: dict[str, Any],
) -> None:
    """Persist one completed runtime trace."""
    initialize_audit_store(db_path)

    with sqlite3.connect(db_path, timeout=10) as connection:
        connection.execute(
            """
            INSERT OR REPLACE INTO rava_audit_log (
                trace_id,
                recorded_at,
                goal,
                policy,
                proposed_tool,
                risk_score,
                verification_level,
                authorization_decision,
                execution_status,
                elapsed_ms,
                error_code,
                trace_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trace["trace_id"],
                trace["started_at"],
                goal,
                policy,
                trace.get("proposed_tool"),
                trace.get("risk_score"),
                trace.get("verification_level"),
                trace.get("authorization_decision"),
                trace.get("execution_status", "unknown"),
                trace.get("elapsed_ms"),
                trace.get("error_code"),
                json.dumps(trace, default=str),
            ),
        )


def get_recent_audit_events(
    db_path: str | Path,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Return recent audit events, newest first."""
    initialize_audit_store(db_path)

    with sqlite3.connect(db_path, timeout=10) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT
                trace_id,
                recorded_at,
                goal,
                policy,
                proposed_tool,
                risk_score,
                verification_level,
                authorization_decision,
                execution_status,
                elapsed_ms,
                error_code,
                trace_json
            FROM rava_audit_log
            ORDER BY recorded_at DESC, rowid DESC
            LIMIT ?
            """,
            (max(1, min(int(limit), 1000)),),
        ).fetchall()

    return [dict(row) for row in rows]
