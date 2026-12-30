
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Snapshot:
    source_path: str
    snapshot_path: str


class SnapshotManager:
    """Creates consistent SQLite snapshots for sandbox recovery."""

    def create_snapshot(
        self,
        database_path: str | Path,
        snapshot_path: str | Path,
    ) -> Snapshot:
        source = Path(database_path).resolve()
        destination = Path(snapshot_path).resolve()

        if not source.is_file():
            raise FileNotFoundError(
                f"Source database not found: {source}"
            )

        if source == destination:
            raise ValueError(
                "Snapshot destination must differ from source."
            )

        destination.parent.mkdir(parents=True, exist_ok=True)

        source_connection = sqlite3.connect(str(source))
        snapshot_connection = sqlite3.connect(str(destination))

        try:
            source_connection.backup(snapshot_connection)
        except Exception:
            snapshot_connection.close()
            destination.unlink(missing_ok=True)
            raise
        else:
            snapshot_connection.close()
        finally:
            source_connection.close()

        return Snapshot(
            source_path=str(source),
            snapshot_path=str(destination),
        )
