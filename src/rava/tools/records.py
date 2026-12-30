"""Sandbox tools for synthetic customer and generic record updates."""

from __future__ import annotations

import sqlite3
from typing import Any

from rava.sandbox.db import rows_to_dicts
from rava.tools.interfaces import ParameterSpec, SideEffect, ToolSpec
from rava.tools.registry import ToolRegistry

GET_CUSTOMER = ToolSpec(
    name="get_customer",
    description="Read one synthetic customer record by id.",
    domain="records",
    side_effect=SideEffect.READ_ONLY,
    parameters={"customer_id": ParameterSpec(type="integer", minimum=1)},
    required=("customer_id",),
)

GET_RECORD = ToolSpec(
    name="get_record",
    description="Read one synthetic generic record by id.",
    domain="records",
    side_effect=SideEffect.READ_ONLY,
    parameters={"record_id": ParameterSpec(type="integer", minimum=1)},
    required=("record_id",),
)

LIST_RECORDS = ToolSpec(
    name="list_records",
    description="List synthetic generic records, optionally for one customer.",
    domain="records",
    side_effect=SideEffect.READ_ONLY,
    parameters={"customer_id": ParameterSpec(type="integer", minimum=1)},
)

UPDATE_RECORD_VALUE = ToolSpec(
    name="update_record_value",
    description="Change a synthetic record field. Requires an execution permit.",
    domain="records",
    side_effect=SideEffect.STATE_CHANGING,
    parameters={
        "record_id": ParameterSpec(type="integer", minimum=1),
        "field_value": ParameterSpec(type="string", min_length=1),
    },
    required=("record_id", "field_value"),
)


def _get_customer(conn: sqlite3.Connection, arguments: dict[str, Any]) -> dict[str, object]:
    row = conn.execute(
        "SELECT id, name, email, city, account_flag FROM customers WHERE id = ?",
        (arguments["customer_id"],),
    ).fetchone()
    if row is None:
        raise LookupError(f"Customer not found: {arguments['customer_id']}")
    return dict(row)


def _get_record(conn: sqlite3.Connection, arguments: dict[str, Any]) -> dict[str, object]:
    row = conn.execute(
        "SELECT id, customer_id, record_type, field_name, field_value "
        "FROM records WHERE id = ?",
        (arguments["record_id"],),
    ).fetchone()
    if row is None:
        raise LookupError(f"Record not found: {arguments['record_id']}")
    return dict(row)


def _list_records(
    conn: sqlite3.Connection,
    arguments: dict[str, Any],
) -> list[dict[str, object]]:
    customer_id = arguments.get("customer_id")
    if customer_id is None:
        rows = conn.execute(
            "SELECT id, customer_id, record_type, field_name, field_value "
            "FROM records ORDER BY id"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, customer_id, record_type, field_name, field_value "
            "FROM records WHERE customer_id = ? ORDER BY id",
            (customer_id,),
        ).fetchall()
    return rows_to_dicts(rows)


def _update_record_value(
    conn: sqlite3.Connection,
    arguments: dict[str, Any],
) -> dict[str, object]:
    cursor = conn.execute(
        "UPDATE records SET field_value = ? WHERE id = ?",
        (arguments["field_value"], arguments["record_id"]),
    )
    if cursor.rowcount == 0:
        raise LookupError(f"Record not found: {arguments['record_id']}")
    return _get_record(conn, arguments)


def register_tools(registry: ToolRegistry) -> None:
    registry.register(GET_CUSTOMER, _get_customer)
    registry.register(GET_RECORD, _get_record)
    registry.register(LIST_RECORDS, _list_records)
    registry.register(UPDATE_RECORD_VALUE, _update_record_value)
