"""Architectural invariant: the planner proposes; only a permit may mutate."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from rava.agent.planner import Planner
from rava.agent.schemas import ProposedAction
from rava.llm.stub import StubPlanner
from rava.runtime.authorization import ExecutionPermit
from rava.sandbox.db import sandbox_connection
from rava.tools.interfaces import SideEffect

SRC = Path(__file__).resolve().parents[1] / "src" / "rava"

FORBIDDEN_IMPORT_PREFIXES = (
    "rava.sandbox",
    "rava.tools.registry",
    "rava.tools.tickets",
    "rava.tools.records",
    "rava.tools.scheduling",
    "rava.tools.orders",
)


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


@pytest.mark.architecture
def test_planner_modules_do_not_import_sandbox_or_registry() -> None:
    for relative in ("agent/planner.py", "llm/stub.py", "agent/schemas.py"):
        imported = _imported_modules(SRC / relative)
        for name in imported:
            for prefix in FORBIDDEN_IMPORT_PREFIXES:
                assert not name.startswith(prefix), f"{relative} imports {name}"


@pytest.mark.architecture
def test_planner_returns_proposals_only() -> None:
    planner = Planner()
    proposals = planner.propose("close-ticket-1")
    assert len(proposals) == 1
    action = proposals[0]
    assert isinstance(action, ProposedAction)
    assert action.tool_name == "update_ticket_status"
    assert action.arguments == {"ticket_id": 1, "status": "closed"}
    examples = planner.example_proposals()
    assert len(examples) == 5
    assert all(isinstance(item, ProposedAction) for item in examples)
    stub = StubPlanner()
    assert stub.propose("unknown-task")[0].tool_name == "list_tickets"


@pytest.mark.architecture
def test_planner_propose_does_not_change_sandbox(db_path: Path) -> None:
    with sandbox_connection(db_path) as conn:
        before = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]
    Planner().propose("close-ticket-1")
    with sandbox_connection(db_path) as conn:
        after = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]
    assert before == after == "open"



@pytest.mark.architecture
def test_mutation_cannot_occur_without_authorized_permit(
    registry, db_path: Path
) -> None:
    denied = registry.invoke(
        "update_ticket_status",
        {"ticket_id": 1, "status": "closed"},
    )

    assert not denied.ok
    assert denied.error_code == "PERMIT_REQUIRED"
    assert denied.side_effect is SideEffect.STATE_CHANGING

    with sandbox_connection(db_path) as conn:
        status = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    assert status == "open"

    # Forged permits must be rejected at construction.
    with pytest.raises(TypeError):
        ExecutionPermit(
            permit_id="permit-x",
            tool_name="cancel_order",
            issued_at="2026-10-15T00:00:00",
        )


@pytest.mark.architecture
def test_matching_permit_is_the_only_mutation_path(
    registry, db_path: Path
) -> None:
    from rava.runtime.controller import RuntimeController
    from rava.agent.schemas import ProposedAction

    controller = RuntimeController(registry)

    trace = controller.handle(
        ProposedAction(
            tool_name="update_ticket_status",
            arguments={"ticket_id": 1, "status": "closed"},
            rationale="Verify authorized mutation",
            task_id="architecture-test",
        )
    )

    assert trace.execution_status == "succeeded"
    assert trace.authorization_decision == "authorized"

    with sandbox_connection(db_path) as conn:
        status = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    assert status == "closed"

