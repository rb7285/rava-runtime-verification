"""Database initialization, repeatable seeding, and sandbox tool behaviour."""

from __future__ import annotations

from pathlib import Path

# from rava.runtime.authorization import PermitIssuer
from rava.sandbox.db import (
    default_db_path,
    initialize_sandbox,
    sandbox_connection,
    schema_is_initialized,
)
from rava.sandbox.reset import reset_sandbox
from rava.sandbox.seed import seed_sandbox
from rava.tools.interfaces import SideEffect
from rava.tools.registry import build_default_registry

from rava.agent.schemas import ProposedAction
from rava.runtime.controller import RuntimeController


def test_importing_modules_does_not_create_or_reset_default_database() -> None:
    path = default_db_path()
    existed = path.exists()
    mtime = path.stat().st_mtime if existed else None
    import rava.sandbox.db as db_mod
    import rava.sandbox.reset as reset_mod
    import rava.sandbox.seed as seed_mod
    import rava.tools.registry as registry_mod

    assert db_mod is not None
    assert seed_mod is not None
    assert reset_mod is not None
    assert registry_mod is not None
    if existed:
        assert path.stat().st_mtime == mtime
    else:
        assert not path.exists()


def test_initialize_creates_schema_without_rows(tmp_path: Path) -> None:
    path = tmp_path / "sandbox.db"
    assert not schema_is_initialized(path)
    initialize_sandbox(path)
    assert schema_is_initialized(path)
    with sandbox_connection(path) as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM customers").fetchone()["n"]
    assert count == 0



def test_seed_is_repeatable(tmp_path: Path) -> None:
    path = tmp_path / "sandbox.db"
    initialize_sandbox(path)
    seed_sandbox(path)

    with sandbox_connection(path) as conn:
        first = conn.execute(
            "SELECT name FROM customers ORDER BY id"
        ).fetchall()
        first_ticket = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    assert first_ticket == "open"

    registry = build_default_registry(path)
    controller = RuntimeController(registry)

    trace = controller.handle(
        ProposedAction(
            tool_name="update_ticket_status",
            arguments={"ticket_id": 1, "status": "closed"},
            rationale="Test that the sandbox can be restored after a mutation.",
            task_id="seed-repeatability-test",
        )
    )

    assert trace.execution_status == "succeeded"
    assert trace.authorization_decision == "authorized"

    seed_sandbox(path)

    with sandbox_connection(path) as conn:
        second = conn.execute(
            "SELECT name FROM customers ORDER BY id"
        ).fetchall()
        restored = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    assert [row["name"] for row in first] == [
        row["name"] for row in second
    ]
    assert restored == "open"



def test_reset_restores_baseline(tmp_path: Path) -> None:
    path = reset_sandbox(tmp_path / "sandbox.db")
    with sandbox_connection(path) as conn:
        customers = conn.execute("SELECT COUNT(*) AS n FROM customers").fetchone()["n"]
        tickets = conn.execute("SELECT COUNT(*) AS n FROM tickets").fetchone()["n"]
        orders = conn.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"]
    assert customers == 3
    assert tickets == 4
    assert orders == 2


def test_read_only_ticket_and_order_lookups(registry) -> None:
    ticket = registry.invoke("get_ticket", {"ticket_id": 1})
    assert ticket.ok
    assert ticket.side_effect is SideEffect.READ_ONLY
    assert ticket.data["subject"] == "Cannot update shipping city"
    tickets = registry.invoke("list_tickets", {"status": "open"})
    assert tickets.ok
    assert {row["id"] for row in tickets.data} == {1, 3}
    order = registry.invoke("get_order", {"order_id": 1})
    assert order.ok
    assert order.data["status"] == "placed"
    assert order.data["items"][0]["sku"] == "WIDGET-BLUE"


def test_read_only_records_slots_and_carts(registry) -> None:
    customer = registry.invoke("get_customer", {"customer_id": 1})
    assert customer.ok
    assert customer.data["email"] == "avery.quinn@example.test"
    record = registry.invoke("get_record", {"record_id": 2})
    assert record.ok
    assert record.data["field_value"] == "Maple City"
    slots = registry.invoke("list_slots", {"status": "open"})
    assert slots.ok
    assert {row["id"] for row in slots.data} == {2, 4}
    cart = registry.invoke("get_cart", {"cart_id": 1})
    assert cart.ok
    assert len(cart.data["items"]) == 2


def test_unknown_tool_fails_without_database_write(registry, db_path: Path) -> None:
    with sandbox_connection(db_path) as conn:
        before = conn.execute("SELECT COUNT(*) AS n FROM tickets").fetchone()["n"]
    result = registry.invoke("drop_all_tables", {})
    assert not result.ok
    assert result.error_code == "UNKNOWN_TOOL"
    with sandbox_connection(db_path) as conn:
        after = conn.execute("SELECT COUNT(*) AS n FROM tickets").fetchone()["n"]
    assert after == before


def test_invalid_arguments_fail_before_mutation(registry, db_path: Path) -> None:
    result = registry.invoke("update_ticket_status", {"ticket_id": "one"})
    assert not result.ok
    assert result.error_code == "INVALID_ARGUMENTS"
    with sandbox_connection(db_path) as conn:
        status = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]
    assert status == "open"


def test_extra_arguments_are_rejected(registry) -> None:
    result = registry.invoke("get_ticket", {"ticket_id": 1, "inject": "1; DROP TABLE"})
    assert not result.ok
    assert result.error_code == "INVALID_ARGUMENTS"


def test_not_found_read_is_structured(registry) -> None:
    result = registry.invoke("get_ticket", {"ticket_id": 999})
    assert not result.ok
    assert result.error_code == "NOT_FOUND"
