import sqlite3

db = sqlite3.connect("data/research_sandbox.db")

tables = [
    "customers",
    "tickets",
    "records",
    "slots",
    "carts",
    "cart_items",
    "orders",
    "order_items",
]

total = 0

for table in tables:
    count = db.execute(
        f"SELECT COUNT(*) FROM {table}"
    ).fetchone()[0]

    total += count
    print(f"{table:15} {count:>6}")

print("-" * 25)
print(f"{'TOTAL':15} {total:>6}")

db.close()