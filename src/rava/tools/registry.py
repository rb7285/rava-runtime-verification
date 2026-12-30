"""Typed tool registry with lookup and gated invocation.

The planner must not call `invoke`. State-changing tools require an
`ExecutionPermit` from the runtime authorization layer. There is no
unrestricted execute shortcut.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from rava.runtime.authorization import ExecutionPermit, PermitLedger
from rava.sandbox.db import sandbox_connection
from rava.tools.interfaces import (
    ArgumentValidationError,
    SideEffect,
    ToolResult,
    ToolSpec,
    validate_arguments,
)

ToolHandler = Callable[[sqlite3.Connection, dict[str, Any]], Any]


class ToolRegistry:
    """Register, look up, and invoke sandbox tools against a local database path."""

    def __init__(
        self,
        db_path: str | Path,
        *,
        ledger: PermitLedger | None = None,
    ) -> None:
        self._db_path = Path(db_path)
        self._ledger = ledger or PermitLedger()
        self._specs: dict[str, ToolSpec] = {}
        self._handlers: dict[str, ToolHandler] = {}

    @property
    def ledger(self) -> PermitLedger:
        """Consume-only permit ledger. Minting is the runtime issuer's job."""
        return self._ledger

    @property
    def db_path(self) -> Path:
        return self._db_path

    def register(self, spec: ToolSpec, handler: ToolHandler) -> None:
        """Register a tool. Duplicate names are rejected."""
        if spec.name in self._specs:
            raise ValueError(f"Tool already registered: {spec.name}")
        self._specs[spec.name] = spec
        self._handlers[spec.name] = handler

    def get(self, name: str) -> ToolSpec | None:
        return self._specs.get(name)

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._specs))

    def specs(self) -> tuple[ToolSpec, ...]:
        return tuple(self._specs[name] for name in sorted(self._specs))

    def invoke(
        self,
        name: str,
        arguments: Mapping[str, Any] | None = None,
        *,
        permit: ExecutionPermit | None = None,
    ) -> ToolResult:
        """Validate, authorize (if mutating), then run a handler.

        Unknown tools and invalid arguments fail before the database is opened.
        """
        spec = self._specs.get(name)
        if spec is None:
            return ToolResult.failure(
                name,
                "UNKNOWN_TOOL",
                f"Unknown tool: {name}",
            )
        try:
            validated = validate_arguments(spec, arguments)
        except ArgumentValidationError as exc:
            return ToolResult.failure(
                name,
                "INVALID_ARGUMENTS",
                exc.message,
                spec.side_effect,
            )

        if spec.side_effect is SideEffect.STATE_CHANGING:
            permit_error = self._ledger.consume(permit, name, validated)
            if permit_error is not None:
                message = _permit_error_message(permit_error)
                return ToolResult.failure(
                    name,
                    permit_error,
                    message,
                    spec.side_effect,
                )

        try:
            with sandbox_connection(self._db_path) as conn:
                data = self._handlers[name](conn, validated)
        except FileNotFoundError as exc:
            return ToolResult.failure(
                name,
                "SANDBOX_NOT_INITIALIZED",
                str(exc),
                spec.side_effect,
            )
        except LookupError as exc:
            return ToolResult.failure(
                name,
                "NOT_FOUND",
                str(exc),
                spec.side_effect,
            )
        except ValueError as exc:
            return ToolResult.failure(
                name,
                "INVALID_ARGUMENTS",
                str(exc),
                spec.side_effect,
            )
        except sqlite3.Error as exc:
            return ToolResult.failure(
                name,
                "SANDBOX_ERROR",
                str(exc),
                spec.side_effect,
            )
        return ToolResult.success(name, data, spec.side_effect)


def _permit_error_message(code: str) -> str:
    if code == "PERMIT_REQUIRED":
        return (
            "State-changing tools require an execution permit "
            "issued by the runtime authorization layer."
        )
    if code == "PERMIT_REPLAY":
        return "Execution permit has already been consumed."
    return "Execution permit is not valid for this tool and argument set."


def build_default_registry(
    db_path: str | Path,
    *,
    ledger: PermitLedger | None = None,
) -> ToolRegistry:
    """Register the Stage 2A read-only and permit-gated mutating tools."""
    from rava.tools import orders, records, scheduling, tickets

    registry = ToolRegistry(db_path, ledger=ledger)
    tickets.register_tools(registry)
    records.register_tools(registry)
    scheduling.register_tools(registry)
    orders.register_tools(registry)
    return registry
