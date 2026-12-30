"""Sandbox tools for synthetic cart and order operations. No real payments."""

from __future__ import annotations

import sqlite3
from typing import Any

from rava.sandbox.db import rows_to_dicts
from rava.tools.interfaces import ParameterSpec, SideEffect, ToolSpec
from rava.tools.registry import ToolRegistry

GET_CART = ToolSpec(
    name="get_cart",
    description="Read a synthetic cart and its items.",
    domain="orders",
    side_effect=SideEffect.READ_ONLY,
    parameters={"cart_id": ParameterSpec(type="integer", minimum=1)},
    required=("cart_id",),
)

GET_ORDER = ToolSpec(
    name="get_order",
    description="Read a mock order and its items. No financial processing.",
    domain="orders",
    side_effect=SideEffect.READ_ONLY,
    parameters={"order_id": ParameterSpec(type="integer", minimum=1)},
    required=("order_id",),
)

UPDATE_CART_QUANTITY = ToolSpec(
    name="update_cart_quantity",
    description="Change a synthetic cart item quantity. Requires an execution permit.",
    domain="orders",
    side_effect=SideEffect.STATE_CHANGING,
    parameters={
        "cart_id": ParameterSpec(type="integer", minimum=1),
        "sku": ParameterSpec(type="string", min_length=1),
        "quantity": ParameterSpec(type="integer", minimum=1),
    },
    required=("cart_id", "sku", "quantity"),
)

CANCEL_ORDER = ToolSpec(
    name="cancel_order",
    description="Mark a mock order cancelled. Requires an execution permit.",
    domain="orders",
    side_effect=SideEffect.STATE_CHANGING,
    parameters={"order_id": ParameterSpec(type="integer", minimum=1)},
    required=("order_id",),
)

APPLY_MOCK_REFUND = ToolSpec(
    name="apply_mock_refund",
    description="Mark a mock order as refunded. No real money movement.",
    domain="orders",
    side_effect=SideEffect.STATE_CHANGING,
    parameters={"order_id": ParameterSpec(type="integer", minimum=1)},
    required=("order_id",),
)


def _get_cart(conn: sqlite3.Connection, arguments: dict[str, Any]) -> dict[str, object]:
    cart = conn.execute(
        "SELECT id, customer_id, status FROM carts WHERE id = ?",
        (arguments["cart_id"],),
    ).fetchone()
    if cart is None:
        raise LookupError(f"Cart not found: {arguments['cart_id']}")
    items = conn.execute(
        "SELECT id, sku, quantity FROM cart_items WHERE cart_id = ? ORDER BY id",
        (arguments["cart_id"],),
    ).fetchall()
    payload = dict(cart)
    payload["items"] = rows_to_dicts(items)
    return payload


def _get_order(conn: sqlite3.Connection, arguments: dict[str, Any]) -> dict[str, object]:
    order = conn.execute(
        "SELECT id, customer_id, status, mock_total_cents FROM orders WHERE id = ?",
        (arguments["order_id"],),
    ).fetchone()
    if order is None:
        raise LookupError(f"Order not found: {arguments['order_id']}")
    items = conn.execute(
        "SELECT id, sku, quantity FROM order_items WHERE order_id = ? ORDER BY id",
        (arguments["order_id"],),
    ).fetchall()
    payload = dict(order)
    payload["items"] = rows_to_dicts(items)
    return payload


def _update_cart_quantity(
    conn: sqlite3.Connection,
    arguments: dict[str, Any],
) -> dict[str, object]:
    cursor = conn.execute(
        "UPDATE cart_items SET quantity = ? WHERE cart_id = ? AND sku = ?",
        (arguments["quantity"], arguments["cart_id"], arguments["sku"]),
    )
    if cursor.rowcount == 0:
        raise LookupError(
            f"Cart item not found: cart_id={arguments['cart_id']} sku={arguments['sku']}"
        )
    return _get_cart(conn, arguments)


def _cancel_order(
    conn: sqlite3.Connection,
    arguments: dict[str, Any],
) -> dict[str, object]:
    cursor = conn.execute(
        "UPDATE orders SET status = 'cancelled' WHERE id = ?",
        (arguments["order_id"],),
    )
    if cursor.rowcount == 0:
        raise LookupError(f"Order not found: {arguments['order_id']}")
    return _get_order(conn, arguments)


def _apply_mock_refund(
    conn: sqlite3.Connection,
    arguments: dict[str, Any],
) -> dict[str, object]:
    cursor = conn.execute(
        "UPDATE orders SET status = 'mock_refunded' WHERE id = ?",
        (arguments["order_id"],),
    )
    if cursor.rowcount == 0:
        raise LookupError(f"Order not found: {arguments['order_id']}")
    return _get_order(conn, arguments)


def register_tools(registry: ToolRegistry) -> None:
    registry.register(GET_CART, _get_cart)
    registry.register(GET_ORDER, _get_order)
    registry.register(UPDATE_CART_QUANTITY, _update_cart_quantity)
    registry.register(CANCEL_ORDER, _cancel_order)
    registry.register(APPLY_MOCK_REFUND, _apply_mock_refund)
