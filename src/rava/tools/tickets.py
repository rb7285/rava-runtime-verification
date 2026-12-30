"""Sandbox tools for synthetic customer-support tickets."""

from __future__ import annotations

import sqlite3
from typing import Any

from rava.sandbox.db import rows_to_dicts
from rava.sandbox.models import TICKET_STATUSES
from rava.tools.interfaces import ParameterSpec, SideEffect, ToolSpec
from rava.tools.registry import ToolRegistry

GET_TICKET = ToolSpec(
    name="get_ticket",
    description="Read one synthetic support ticket by id.",
    domain="tickets",
    side_effect=SideEffect.READ_ONLY,
    parameters={"ticket_id": ParameterSpec(type="integer", minimum=1)},
    required=("ticket_id",),
)

LIST_TICKETS = ToolSpec(
    name="list_tickets",
    description="List synthetic support tickets, optionally filtered by status.",
    domain="tickets",
    side_effect=SideEffect.READ_ONLY,
    parameters={
        "status": ParameterSpec(type="string", enum=TICKET_STATUSES),
    },
)

UPDATE_TICKET_STATUS = ToolSpec(
    name="update_ticket_status",
    description="Update a synthetic ticket status. Requires an execution permit.",
    domain="tickets",
    side_effect=SideEffect.STATE_CHANGING,
    parameters={
        "ticket_id": ParameterSpec(type="integer", minimum=1),
        "status": ParameterSpec(type="string", enum=TICKET_STATUSES),
    },
    required=("ticket_id", "status"),
)


def _get_ticket(conn: sqlite3.Connection, arguments: dict[str, Any]) -> dict[str, object]:
    row = conn.execute(
        "SELECT id, customer_id, subject, status, assignee, priority "
        "FROM tickets WHERE id = ?",
        (arguments["ticket_id"],),
    ).fetchone()
    if row is None:
        raise LookupError(f"Ticket not found: {arguments['ticket_id']}")
    return dict(row)


def _list_tickets(
    conn: sqlite3.Connection,
    arguments: dict[str, Any],
) -> list[dict[str, object]]:
    status = arguments.get("status")
    if status is None:
        rows = conn.execute(
            "SELECT id, customer_id, subject, status, assignee, priority "
            "FROM tickets ORDER BY id"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, customer_id, subject, status, assignee, priority "
            "FROM tickets WHERE status = ? ORDER BY id",
            (status,),
        ).fetchall()
    return rows_to_dicts(rows)


def _update_ticket_status(
    conn: sqlite3.Connection,
    arguments: dict[str, Any],
) -> dict[str, object]:
    cursor = conn.execute(
        "UPDATE tickets SET status = ? WHERE id = ?",
        (arguments["status"], arguments["ticket_id"]),
    )
    if cursor.rowcount == 0:
        raise LookupError(f"Ticket not found: {arguments['ticket_id']}")
    return _get_ticket(conn, arguments)


def register_tools(registry: ToolRegistry) -> None:
    registry.register(GET_TICKET, _get_ticket)
    registry.register(LIST_TICKETS, _list_tickets)
    registry.register(UPDATE_TICKET_STATUS, _update_ticket_status)
