"""Shared fixtures. Each test uses an isolated temporary sandbox database."""

from __future__ import annotations

from pathlib import Path

import pytest

from rava.sandbox.db import initialize_sandbox
from rava.sandbox.seed import seed_sandbox
from rava.tools.registry import ToolRegistry, build_default_registry


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "sandbox.db"
    initialize_sandbox(path)
    seed_sandbox(path)
    return path


@pytest.fixture
def registry(db_path: Path) -> ToolRegistry:
    return build_default_registry(db_path)
