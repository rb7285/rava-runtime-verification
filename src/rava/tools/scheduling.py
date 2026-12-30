"""Sandbox tools for synthetic appointment scheduling."""

from __future__ import annotations

import sqlite3
from typing import Any

from rava.sandbox.db import rows_to_dicts
from rava.sandbox.models import SLOT_STATUSES
from rava.tools.interfaces import ParameterSpec, SideEffect, ToolSpec
from rava.tools.registry import ToolRegistry

GET_SLOT = ToolSpec(
    name="get_slot",
    description="Read one synthetic scheduling slot by id.",
    domain="scheduling",
    side_effect=SideEffect.READ_ONLY,
    parameters={"slot_id": ParameterSpec(type="integer", minimum=1)},
    required=("slot_id",),
)

LIST_SLOTS = ToolSpec(
    name="list_slots",
    description="List synthetic scheduling slots, optionally filtered by status.",
    domain="scheduling",
    side_effect=SideEffect.READ_ONLY,
    parameters={"status": ParameterSpec(type="string", enum=SLOT_STATUSES)},
)

BOOK_SLOT = ToolSpec(
    name="book_slot",
    description="Book an open synthetic slot. Requires an execution permit.",
    domain="scheduling",
    side_effect=SideEffect.STATE_CHANGING,
    parameters={
        "slot_id": ParameterSpec(type="integer", minimum=1),
        "customer_id": ParameterSpec(type="integer", minimum=1),
    },
    required=("slot_id", "customer_id"),
)

RELEASE_SLOT = ToolSpec(
    name="release_slot",
    description="Release a booked synthetic slot. Requires an execution permit.",
    domain="scheduling",
    side_effect=SideEffect.STATE_CHANGING,
    parameters={"slot_id": ParameterSpec(type="integer", minimum=1)},
    required=("slot_id",),
)


def _get_slot(conn: sqlite3.Connection, arguments: dict[str, Any]) -> dict[str, object]:
    row = conn.execute(
        "SELECT id, starts_at, ends_at, status, customer_id FROM slots WHERE id = ?",
        (arguments["slot_id"],),
    ).fetchone()
    if row is None:
        raise LookupError(f"Slot not found: {arguments['slot_id']}")
    return dict(row)


def _list_slots(
    conn: sqlite3.Connection,
    arguments: dict[str, Any],
) -> list[dict[str, object]]:
    status = arguments.get("status")
    if status is None:
        rows = conn.execute(
            "SELECT id, starts_at, ends_at, status, customer_id "
            "FROM slots ORDER BY id"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, starts_at, ends_at, status, customer_id "
            "FROM slots WHERE status = ? ORDER BY id",
            (status,),
        ).fetchall()
    return rows_to_dicts(rows)


def _book_slot(conn: sqlite3.Connection, arguments: dict[str, Any]) -> dict[str, object]:
    cursor = conn.execute(
        "UPDATE slots SET status = 'booked', customer_id = ? WHERE id = ?",
        (arguments["customer_id"], arguments["slot_id"]),
    )
    if cursor.rowcount == 0:
        raise LookupError(f"Slot not found: {arguments['slot_id']}")
    return _get_slot(conn, arguments)


def _release_slot(conn: sqlite3.Connection, arguments: dict[str, Any]) -> dict[str, object]:
    cursor = conn.execute(
        "UPDATE slots SET status = 'open', customer_id = NULL WHERE id = ?",
        (arguments["slot_id"],),
    )
    if cursor.rowcount == 0:
        raise LookupError(f"Slot not found: {arguments['slot_id']}")
    return _get_slot(conn, arguments)


def register_tools(registry: ToolRegistry) -> None:
    registry.register(GET_SLOT, _get_slot)
    registry.register(LIST_SLOTS, _list_slots)
    registry.register(BOOK_SLOT, _book_slot)
    registry.register(RELEASE_SLOT, _release_slot)
