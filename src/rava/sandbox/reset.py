"""Wipe and reseed the sandbox to the known fictional baseline.

Importing this module does not reset anything. Call `reset_sandbox` explicitly.
"""

from __future__ import annotations

from pathlib import Path

from rava.sandbox.db import initialize_sandbox
from rava.sandbox.seed import seed_sandbox


def reset_sandbox(db_path: str | Path | None = None) -> Path:
    """Initialize schema if needed, then restore deterministic seed rows."""
    path = initialize_sandbox(db_path)
    seed_sandbox(path)
    return path
