"""Explicitly initialize and seed the local synthetic sandbox.

This script is an opt-in command. Importing rava modules does not seed data.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from rava.sandbox.db import default_db_path  # noqa: E402
from rava.sandbox.reset import reset_sandbox  # noqa: E402


def main() -> None:
    path = default_db_path()
    reset_sandbox(path)
    print(f"Sandbox initialized and seeded at {path}")


if __name__ == "__main__":
    main()
