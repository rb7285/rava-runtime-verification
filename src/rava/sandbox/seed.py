"""Deterministic fictional seed data for the local sandbox.

All names, emails, and order identifiers are synthetic. Seeding runs only
when `seed_sandbox` is called explicitly.
"""

from __future__ import annotations

from pathlib import Path

from rava.sandbox.db import sandbox_connection
from rava.sandbox.models import TABLE_CLEAR_ORDER

# Stable primary keys so tests and the stub planner can refer to the same IDs.
CUSTOMERS: tuple[tuple[object, ...], ...] = (
    (1, "Avery Quinn", "avery.quinn@example.test", "Maple City", "standard"),
    (2, "Jordan Pike", "jordan.pike@example.test", "Cedar Falls", "standard"),
    (3, "Riley Chen", "riley.chen@example.test", "Pine Harbor", "flagged"),
)

TICKETS: tuple[tuple[object, ...], ...] = (
    (1, 1, "Cannot update shipping city", "open", "Alex Rivera", "medium"),
    (2, 2, "Request to close resolved inquiry", "pending", "Sam Patel", "low"),
    (3, 3, "Account flag review", "open", "Alex Rivera", "high"),
    (4, 1, "Follow-up after password reset", "closed", "Sam Patel", "low"),
)

RECORDS: tuple[tuple[object, ...], ...] = (
    (1, 1, "contact", "email", "avery.quinn@example.test"),
    (2, 1, "address", "city", "Maple City"),
    (3, 2, "contact", "email", "jordan.pike@example.test"),
    (4, 3, "account_flag", "account_flag", "flagged"),
)

SLOTS: tuple[tuple[object, ...], ...] = (
    (1, "2026-11-02T09:00:00", "2026-11-02T09:30:00", "booked", 1),
    (2, "2026-11-02T10:00:00", "2026-11-02T10:30:00", "open", None),
    (3, "2026-11-03T14:00:00", "2026-11-03T14:45:00", "booked", 2),
    (4, "2026-11-03T15:00:00", "2026-11-03T15:45:00", "open", None),
)

CARTS: tuple[tuple[object, ...], ...] = (
    (1, 1, "active"),
    (2, 2, "checked_out"),
)

CART_ITEMS: tuple[tuple[object, ...], ...] = (
    (1, 1, "WIDGET-BLUE", 2),
    (2, 1, "GADGET-GREEN", 1),
    (3, 2, "WIDGET-BLUE", 1),
)

ORDERS: tuple[tuple[object, ...], ...] = (
    (1, 2, "placed", 2599),
    (2, 3, "placed", 1099),
)

ORDER_ITEMS: tuple[tuple[object, ...], ...] = (
    (1, 1, "WIDGET-BLUE", 1),
    (2, 2, "GADGET-GREEN", 1),
)


def clear_sandbox_rows(db_path: str | Path) -> None:
    """Delete all rows while keeping schema. Does not create the database."""
    with sandbox_connection(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        for table in TABLE_CLEAR_ORDER:
            conn.execute(f"DELETE FROM {table}")


def seed_sandbox(db_path: str | Path) -> None:
    """Insert the fictional baseline. Repeatable: clears rows first, then inserts."""
    with sandbox_connection(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        for table in TABLE_CLEAR_ORDER:
            conn.execute(f"DELETE FROM {table}")
        conn.executemany(
            "INSERT INTO customers (id, name, email, city, account_flag) "
            "VALUES (?, ?, ?, ?, ?)",
            CUSTOMERS,
        )
        conn.executemany(
            "INSERT INTO tickets "
            "(id, customer_id, subject, status, assignee, priority) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            TICKETS,
        )
        conn.executemany(
            "INSERT INTO records "
            "(id, customer_id, record_type, field_name, field_value) "
            "VALUES (?, ?, ?, ?, ?)",
            RECORDS,
        )
        conn.executemany(
            "INSERT INTO slots (id, starts_at, ends_at, status, customer_id) "
            "VALUES (?, ?, ?, ?, ?)",
            SLOTS,
        )
        conn.executemany(
            "INSERT INTO carts (id, customer_id, status) VALUES (?, ?, ?)",
            CARTS,
        )
        conn.executemany(
            "INSERT INTO cart_items (id, cart_id, sku, quantity) VALUES (?, ?, ?, ?)",
            CART_ITEMS,
        )
        conn.executemany(
            "INSERT INTO orders (id, customer_id, status, mock_total_cents) "
            "VALUES (?, ?, ?, ?)",
            ORDERS,
        )
        conn.executemany(
            "INSERT INTO order_items (id, order_id, sku, quantity) "
            "VALUES (?, ?, ?, ?)",
            ORDER_ITEMS,
        )


def baseline_customer_count() -> int:
    """Number of fictional customers in the canonical seed."""
    return len(CUSTOMERS)
