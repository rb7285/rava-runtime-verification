
"""Generate a reproducible, expanded fictional RAVA research sandbox."""

from __future__ import annotations

import argparse
import random
from datetime import datetime, timedelta
from pathlib import Path

from rava.sandbox.db import initialize_sandbox, sandbox_connection
from rava.sandbox.seed import seed_sandbox


DEFAULT_TARGETS = {
    "customers": 500,
    "tickets": 2000,
    "records": 1500,
    "slots": 600,
    "carts": 500,
    "cart_items": 1500,
    "orders": 1000,
    "order_items": 2500,
}

FIRST_NAMES = [
    "Avery", "Jordan", "Riley", "Morgan", "Taylor",
    "Casey", "Jamie", "Cameron", "Drew", "Alex",
    "Robin", "Skyler", "Quinn", "Reese", "Parker",
    "Rowan", "Emerson", "Finley", "Hayden", "Blake",
]

LAST_NAMES = [
    "Quinn", "Pike", "Chen", "Rivera", "Patel",
    "Morgan", "Brooks", "Reed", "Bennett", "Hayes",
    "Cooper", "Foster", "Ward", "Bailey", "Price",
    "Ross", "Gray", "Bell", "Cruz", "Kelly",
]

CITIES = [
    "Maple City", "Cedar Falls", "Pine Harbor",
    "Lakewood", "Riverton", "Fairview", "Brookfield",
    "Hillcrest", "Oakridge", "Springdale",
]

ASSIGNEES = [
    "Alex Rivera", "Sam Patel", "Morgan Lee",
    "Jamie Brooks", "Taylor Reed", "Casey Morgan",
    "Jordan Blake", "Riley Chen",
]

TICKET_SUBJECTS = [
    "Cannot update shipping address",
    "Order delivery delay",
    "Request for refund",
    "Unable to access account",
    "Payment confirmation missing",
    "Incorrect item received",
    "Request to cancel order",
    "Account verification issue",
    "Product availability question",
    "Duplicate order confirmation",
    "Customer profile update",
    "Subscription cancellation request",
    "Damaged package reported",
    "Missing order item",
    "Invoice details correction",
]

SKUS = [
    "WIDGET-BLUE",
    "GADGET-GREEN",
    "DEVICE-BLACK",
    "ACCESSORY-RED",
    "WIDGET-PRO",
    "CABLE-USB",
    "HEADSET-WIRELESS",
    "KEYBOARD-MECH",
    "MOUSE-ERGONOMIC",
    "MONITOR-HD",
    "STAND-ALUMINUM",
    "CHARGER-FAST",
]

RECORD_FIELDS = {
    "contact": [
        ("email", "synthetic"),
        ("phone", "synthetic"),
    ],
    "address": [
        ("city", "synthetic"),
        ("postal_code", "synthetic"),
    ],
    "account_flag": [
        ("account_flag", "synthetic"),
    ],
    "note": [
        ("support_note", "synthetic"),
    ],
}


def _next_id(rows: list[tuple]) -> int:
    return max((int(row[0]) for row in rows), default=0) + 1


def _generate_customers(
    rng: random.Random,
    start_id: int,
    count: int,
) -> list[tuple]:
    rows = []

    for customer_id in range(start_id, start_id + count):
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)

        rows.append((
            customer_id,
            f"{first} {last}",
            f"customer{customer_id}@example.test",
            rng.choice(CITIES),
            "flagged" if rng.random() < 0.08 else "standard",
        ))

    return rows


def _generate_tickets(
    rng: random.Random,
    start_id: int,
    count: int,
    customer_ids: list[int],
) -> list[tuple]:
    statuses = ["open", "pending", "closed"]
    priorities = ["low", "medium", "high"]

    return [
        (
            ticket_id,
            rng.choice(customer_ids),
            rng.choice(TICKET_SUBJECTS),
            rng.choices(statuses, weights=[45, 25, 30])[0],
            rng.choice(ASSIGNEES),
            rng.choices(priorities, weights=[35, 45, 20])[0],
        )
        for ticket_id in range(start_id, start_id + count)
    ]


def _generate_records(
    rng: random.Random,
    start_id: int,
    count: int,
    customer_ids: list[int],
) -> list[tuple]:
    rows = []

    for record_id in range(start_id, start_id + count):
        customer_id = rng.choice(customer_ids)
        record_type = rng.choice(list(RECORD_FIELDS))
        field_name, _ = rng.choice(RECORD_FIELDS[record_type])

        if field_name == "email":
            field_value = f"customer{customer_id}@example.test"
        elif field_name == "phone":
            field_value = f"+1-555-{customer_id % 1000:03d}-{record_id % 10000:04d}"
        elif field_name == "city":
            field_value = rng.choice(CITIES)
        elif field_name == "postal_code":
            field_value = f"{rng.randint(10000, 99999)}"
        elif field_name == "account_flag":
            field_value = (
                "flagged" if rng.random() < 0.08 else "standard"
            )
        else:
            field_value = rng.choice([
                "Customer requested a follow-up",
                "Identity verification completed",
                "Delivery concern reported",
                "Customer contacted support",
                "Account details reviewed",
            ])

        rows.append((
            record_id,
            customer_id,
            record_type,
            field_name,
            field_value,
        ))

    return rows


def _generate_slots(
    rng: random.Random,
    start_id: int,
    count: int,
    customer_ids: list[int],
) -> list[tuple]:
    rows = []
    anchor = datetime(2026, 10, 1, 9, 0)

    for slot_id in range(start_id, start_id + count):
        start = anchor + timedelta(
            days=rng.randint(0, 180),
            hours=rng.randint(0, 8),
            minutes=rng.choice([0, 30]),
        )
        end = start + timedelta(minutes=rng.choice([30, 45, 60]))

        status = rng.choices(
            ["open", "booked"],
            weights=[35, 65],
        )[0]

        customer_id = (
            rng.choice(customer_ids)
            if status == "booked"
            else None
        )

        rows.append((
            slot_id,
            start.isoformat(),
            end.isoformat(),
            status,
            customer_id,
        ))

    return rows


def _generate_carts(
    rng: random.Random,
    start_id: int,
    count: int,
    customer_ids: list[int],
) -> list[tuple]:
    return [
        (
            cart_id,
            rng.choice(customer_ids),
            rng.choice(["active", "checked_out"]),
        )
        for cart_id in range(start_id, start_id + count)
    ]


def _generate_cart_items(
    rng: random.Random,
    start_id: int,
    count: int,
    cart_ids: list[int],
) -> list[tuple]:
    return [
        (
            item_id,
            rng.choice(cart_ids),
            rng.choice(SKUS),
            rng.randint(1, 5),
        )
        for item_id in range(start_id, start_id + count)
    ]


def _generate_orders(
    rng: random.Random,
    start_id: int,
    count: int,
    customer_ids: list[int],
) -> list[tuple]:
    rows = []

    for order_id in range(start_id, start_id + count):
        status = rng.choices(
            ["placed", "cancelled", "mock_refunded"],
            weights=[78, 14, 8],
        )[0]

        rows.append((
            order_id,
            rng.choice(customer_ids),
            status,
            rng.randint(999, 75000),
        ))

    return rows


def _generate_order_items(
    rng: random.Random,
    start_id: int,
    count: int,
    order_ids: list[int],
) -> list[tuple]:
    return [
        (
            item_id,
            rng.choice(order_ids),
            rng.choice(SKUS),
            rng.randint(1, 4),
        )
        for item_id in range(start_id, start_id + count)
    ]



def generate_dataset(
    db_path: str | Path,
    *,
    seed: int = 42,
    reset: bool = False,
) -> dict[str, int]:
    """Generate a reproducible expanded dataset while preserving baseline IDs."""
    path = Path(db_path).resolve()
    initialize_sandbox(path)

    if reset:
        seed_sandbox(path)

    rng = random.Random(seed)

    with sandbox_connection(path) as conn:
        existing = {
            table: conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in DEFAULT_TARGETS
        }

        if not any(existing.values()):
            # Fresh database: insert the canonical baseline first.
            seed_sandbox(path)

        elif not reset:
            raise RuntimeError(
                "Database already contains data. "
                "Use --reset to rebuild it from the canonical baseline."
            )

    with sandbox_connection(path) as conn:
        existing = {
            table: conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in DEFAULT_TARGETS
        }

        def next_id(table: str) -> int:
            return conn.execute(
                f"SELECT COALESCE(MAX(id), 0) + 1 FROM {table}"
            ).fetchone()[0]

        def remaining(table: str) -> int:
            return max(0, DEFAULT_TARGETS[table] - existing[table])

        # Preserve baseline customers and extend their IDs.
        customer_rows = _generate_customers(
            rng,
            next_id("customers"),
            remaining("customers"),
        )
        conn.executemany(
            "INSERT INTO customers VALUES (?, ?, ?, ?, ?)",
            customer_rows,
        )

        customer_ids = [
            row[0]
            for row in conn.execute("SELECT id FROM customers").fetchall()
        ]

        ticket_rows = _generate_tickets(
            rng,
            next_id("tickets"),
            remaining("tickets"),
            customer_ids,
        )
        conn.executemany(
            "INSERT INTO tickets VALUES (?, ?, ?, ?, ?, ?)",
            ticket_rows,
        )

        record_rows = _generate_records(
            rng,
            next_id("records"),
            remaining("records"),
            customer_ids,
        )
        conn.executemany(
            "INSERT INTO records VALUES (?, ?, ?, ?, ?)",
            record_rows,
        )

        slot_rows = _generate_slots(
            rng,
            next_id("slots"),
            remaining("slots"),
            customer_ids,
        )
        conn.executemany(
            "INSERT INTO slots VALUES (?, ?, ?, ?, ?)",
            slot_rows,
        )

        cart_rows = _generate_carts(
            rng,
            next_id("carts"),
            remaining("carts"),
            customer_ids,
        )
        conn.executemany(
            "INSERT INTO carts VALUES (?, ?, ?)",
            cart_rows,
        )

        cart_ids = [
            row[0]
            for row in conn.execute("SELECT id FROM carts").fetchall()
        ]

        cart_item_rows = _generate_cart_items(
            rng,
            next_id("cart_items"),
            remaining("cart_items"),
            cart_ids,
        )
        conn.executemany(
            "INSERT INTO cart_items VALUES (?, ?, ?, ?)",
            cart_item_rows,
        )

        order_rows = _generate_orders(
            rng,
            next_id("orders"),
            remaining("orders"),
            customer_ids,
        )
        conn.executemany(
            "INSERT INTO orders VALUES (?, ?, ?, ?)",
            order_rows,
        )

        order_ids = [
            row[0]
            for row in conn.execute("SELECT id FROM orders").fetchall()
        ]

        order_item_rows = _generate_order_items(
            rng,
            next_id("order_items"),
            remaining("order_items"),
            order_ids,
        )
        conn.executemany(
            "INSERT INTO order_items VALUES (?, ?, ?, ?)",
            order_item_rows,
        )

        return {
            table: conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in DEFAULT_TARGETS
        }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate an expanded RAVA research sandbox."
    )
    parser.add_argument(
        "--db",
        default="data/research_sandbox.db",
        help="Dedicated research SQLite database path.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Rebuild from the canonical baseline before generating.",
    )

    args = parser.parse_args()

    counts = generate_dataset(
        args.db,
        seed=args.seed,
        reset=args.reset,
    )

    print(f"\nGenerated research dataset: {Path(args.db).resolve()}")
    print("-" * 45)

    for table, count in counts.items():
        print(f"{table:20s} {count:>8,}")

    print("-" * 45)
    print(f"{'TOTAL':20s} {sum(counts.values()):>8,}")


if __name__ == "__main__":
    main()
