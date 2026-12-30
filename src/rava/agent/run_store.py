
"""Persistent storage for RAVA agent runs and execution traces."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from contextlib import contextmanager


class AgentRunStore:
    """Store agent runs and their action traces in SQLite."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path).resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    
    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")

        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()


    def initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS agent_runs (
                    run_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    goal TEXT,
                    status TEXT NOT NULL,
                    steps_completed INTEGER NOT NULL DEFAULT 0,
                    stop_reason TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS agent_run_traces (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    step_number INTEGER NOT NULL,
                    trace_id TEXT NOT NULL,
                    trace_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(run_id)
                        REFERENCES agent_runs(run_id),
                    UNIQUE(run_id, step_number)
                );

                CREATE INDEX IF NOT EXISTS idx_agent_runs_created
                ON agent_runs(created_at DESC);

                CREATE INDEX IF NOT EXISTS idx_agent_traces_run
                ON agent_run_traces(run_id, step_number);
                """
            )

    def create_run(
        self,
        run_id: str,
        task_id: str,
        goal: str | None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO agent_runs (
                    run_id,
                    task_id,
                    goal,
                    status,
                    steps_completed,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, 'pending', 0, ?, ?)
                """,
                (run_id, task_id, goal, now, now),
            )

    def update_run(
        self,
        run_id: str,
        *,
        status: str,
        steps_completed: int,
        stop_reason: str | None = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE agent_runs
                SET status = ?,
                    steps_completed = ?,
                    stop_reason = ?,
                    updated_at = ?
                WHERE run_id = ?
                """,
                (
                    status,
                    steps_completed,
                    stop_reason,
                    now,
                    run_id,
                ),
            )

            if cursor.rowcount == 0:
                raise LookupError(f"Agent run not found: {run_id}")

    def add_trace(
        self,
        run_id: str,
        step_number: int,
        trace: Any,
    ) -> None:
        trace_data = (
            trace.to_dict()
            if hasattr(trace, "to_dict")
            else trace
        )

        if not isinstance(trace_data, dict):
            raise TypeError("Trace must be a dictionary or expose to_dict().")

        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO agent_run_traces (
                    run_id,
                    step_number,
                    trace_id,
                    trace_json,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    step_number,
                    str(trace_data.get("trace_id", "")),
                    json.dumps(trace_data, default=str),
                    now,
                ),
            )

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM agent_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()

            if row is None:
                return None

            run = dict(row)

            traces = connection.execute(
                """
                SELECT step_number, trace_json
                FROM agent_run_traces
                WHERE run_id = ?
                ORDER BY step_number ASC
                """,
                (run_id,),
            ).fetchall()

            run["traces"] = [
                {
                    "step_number": item["step_number"],
                    **json.loads(item["trace_json"]),
                }
                for item in traces
            ]

            return run

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")

        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM agent_runs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

            return [dict(row) for row in rows]
