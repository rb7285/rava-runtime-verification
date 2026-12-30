"""Sandbox table definitions for the four synthetic domains.

Schema is applied only when `initialize_sandbox` is called. Importing this
module does not create files or open a database.
"""

from __future__ import annotations

TICKET_STATUSES: tuple[str, ...] = ("open", "pending", "closed")
SLOT_STATUSES: tuple[str, ...] = ("open", "booked")
CART_STATUSES: tuple[str, ...] = ("active", "checked_out")
ORDER_STATUSES: tuple[str, ...] = ("placed", "cancelled", "mock_refunded")
RECORD_TYPES: tuple[str, ...] = ("contact", "address", "account_flag", "note")
ACCOUNT_FLAGS: tuple[str, ...] = ("standard", "flagged")

# Delete children before parents so foreign keys stay satisfied.
TABLE_CLEAR_ORDER: tuple[str, ...] = (
    "order_items",
    "cart_items",
    "orders",
    "carts",
    "tickets",
    "records",
    "slots",
    "customers",
)

SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS customers (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        email TEXT NOT NULL,
        city TEXT NOT NULL,
        account_flag TEXT NOT NULL CHECK (account_flag IN ('standard', 'flagged'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY,
        customer_id INTEGER NOT NULL REFERENCES customers(id),
        subject TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('open', 'pending', 'closed')),
        assignee TEXT NOT NULL,
        priority TEXT NOT NULL CHECK (priority IN ('low', 'medium', 'high'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS records (
        id INTEGER PRIMARY KEY,
        customer_id INTEGER NOT NULL REFERENCES customers(id),
        record_type TEXT NOT NULL CHECK (
            record_type IN ('contact', 'address', 'account_flag', 'note')
        ),
        field_name TEXT NOT NULL,
        field_value TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS slots (
        id INTEGER PRIMARY KEY,
        starts_at TEXT NOT NULL,
        ends_at TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('open', 'booked')),
        customer_id INTEGER REFERENCES customers(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS carts (
        id INTEGER PRIMARY KEY,
        customer_id INTEGER NOT NULL REFERENCES customers(id),
        status TEXT NOT NULL CHECK (status IN ('active', 'checked_out'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS cart_items (
        id INTEGER PRIMARY KEY,
        cart_id INTEGER NOT NULL REFERENCES carts(id),
        sku TEXT NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity >= 1)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY,
        customer_id INTEGER NOT NULL REFERENCES customers(id),
        status TEXT NOT NULL CHECK (
            status IN ('placed', 'cancelled', 'mock_refunded')
        ),
        mock_total_cents INTEGER NOT NULL CHECK (mock_total_cents >= 0)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS order_items (
        id INTEGER PRIMARY KEY,
        order_id INTEGER NOT NULL REFERENCES orders(id),
        sku TEXT NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity >= 1)
    )
    """,
)
