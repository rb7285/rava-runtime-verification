
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RecoveryResult:
    success: bool
    message: str
    restored_database: str | None = None


class SandboxCompensator:
    """Restores an isolated SQLite sandbox from a snapshot."""

    def restore(
        self,
        snapshot_path: str | Path,
        target_database_path: str | Path,
    ) -> RecoveryResult:
        snapshot = Path(snapshot_path).resolve()
        target = Path(target_database_path).resolve()

        if not snapshot.is_file():
            return RecoveryResult(
                success=False,
                message=f"Snapshot not found: {snapshot}",
            )

        if snapshot == target:
            return RecoveryResult(
                success=False,
                message="Snapshot and target must be different.",
            )

        target.parent.mkdir(parents=True, exist_ok=True)

        try:
            source_connection = sqlite3.connect(
                f"file:{snapshot.as_posix()}?mode=ro",
                uri=True,
            )
            target_connection = sqlite3.connect(str(target))

            try:
                source_connection.backup(target_connection)
            finally:
                target_connection.close()
                source_connection.close()

            return RecoveryResult(
                success=True,
                message="Sandbox restored successfully.",
                restored_database=str(target),
            )

        except (sqlite3.Error, OSError) as exc:
            return RecoveryResult(
                success=False,
                message=f"Recovery failed: {exc}",
            )
