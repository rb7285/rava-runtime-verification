
"""Tests for the runtime authorization and execution boundary."""

from __future__ import annotations

import json

import pytest

from rava.agent.schemas import ProposedAction
from rava.runtime.authorization import ExecutionPermit, PermitIssuer
from rava.runtime.controller import RuntimeController
from rava.tools.interfaces import SideEffect
from rava.tools.registry import build_default_registry
from rava.sandbox.db import sandbox_connection


def make_action(
    tool_name: str,
    arguments: dict,
) -> ProposedAction:
    """Create a planner proposal without executing it."""
    return ProposedAction(
        tool_name=tool_name,
        arguments=arguments,
        rationale="Runtime controller test",
        task_id="runtime-test",
    )


def test_read_only_action_succeeds_and_is_traced(registry) -> None:
    controller = RuntimeController(registry)

    trace = controller.handle(
        make_action("get_ticket", {"ticket_id": 1})
    )

    assert trace.execution_status == "succeeded"
    assert trace.authorization_decision == "not_required"
    assert trace.result["ok"] is True
    assert trace.side_effect == SideEffect.READ_ONLY.value
    assert len(controller.traces) == 1


def test_controller_authorizes_mutation(registry, db_path) -> None:
    controller = RuntimeController(registry)

    trace = controller.handle(
        make_action(
            "update_ticket_status",
            {"ticket_id": 1, "status": "closed"},
        )
    )

    assert trace.execution_status == "succeeded"
    assert trace.authorization_decision == "authorized"
    assert trace.permit_id is not None

    with sandbox_connection(db_path) as conn:
        status = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    assert status == "closed"


def test_mutation_without_permit_is_rejected(registry, db_path) -> None:
    result = registry.invoke(
        "update_ticket_status",
        {"ticket_id": 1, "status": "closed"},
    )

    assert not result.ok
    assert result.error_code == "PERMIT_REQUIRED"

    with sandbox_connection(db_path) as conn:
        status = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    assert status == "open"


def test_permit_cannot_be_constructed_directly() -> None:
    with pytest.raises(TypeError):
        ExecutionPermit(
            permit_id="forged",
            tool_name="update_ticket_status",
        )


def test_permit_argument_scope_mismatch_is_rejected(
    registry, db_path
) -> None:
    issuer = PermitIssuer(registry.ledger)

    permit = issuer.issue(
        "update_ticket_status",
        {"ticket_id": 1, "status": "closed"},
    )

    result = registry.invoke(
        "update_ticket_status",
        {"ticket_id": 1, "status": "open"},
        permit=permit,
    )

    assert not result.ok
    assert result.error_code == "PERMIT_INVALID"

    with sandbox_connection(db_path) as conn:
        status = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    assert status == "open"


def test_consumed_permit_cannot_be_replayed(
    registry, db_path
) -> None:
    issuer = PermitIssuer(registry.ledger)
    arguments = {"ticket_id": 1, "status": "closed"}
    permit = issuer.issue("update_ticket_status", arguments)

    first = registry.invoke(
        "update_ticket_status", arguments, permit=permit
    )
    second = registry.invoke(
        "update_ticket_status", arguments, permit=permit
    )

    assert first.ok
    assert not second.ok
    assert second.error_code == "PERMIT_REPLAY"

    with sandbox_connection(db_path) as conn:
        status = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    assert status == "closed"


def test_invalid_arguments_are_traced_without_mutation(
    registry, db_path
) -> None:
    controller = RuntimeController(registry)

    trace = controller.handle(
        make_action(
            "update_ticket_status",
            {"ticket_id": "not-an-integer", "status": "closed"},
        )
    )

    assert trace.execution_status == "failed"
    assert trace.authorization_decision == "denied"
    assert trace.error_code == "INVALID_ARGUMENTS"

    with sandbox_connection(db_path) as conn:
        status = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    assert status == "open"


def test_unknown_tool_is_denied_and_traced(registry) -> None:
    controller = RuntimeController(registry)

    trace = controller.handle(
        make_action("unknown_tool", {})
    )

    assert trace.execution_status == "failed"
    assert trace.authorization_decision == "denied"
    assert trace.error_code == "UNKNOWN_TOOL"
    assert len(controller.traces) == 1


def test_trace_is_json_serializable_and_has_unique_id(registry) -> None:
    controller = RuntimeController(registry)

    first = controller.handle(
        make_action("get_ticket", {"ticket_id": 1})
    )
    second = controller.handle(
        make_action("get_ticket", {"ticket_id": 2})
    )

    encoded = json.dumps(first.to_dict())
    decoded = json.loads(encoded)

    assert decoded["trace_id"] == first.trace_id
    assert decoded["execution_status"] == "succeeded"
    assert first.trace_id != second.trace_id
    assert first.elapsed_ms >= 0
    assert first.started_at
    assert first.ended_at


def test_planner_proposal_alone_does_not_mutate(
    registry, db_path
) -> None:
    proposal = make_action(
        "update_ticket_status",
        {"ticket_id": 1, "status": "closed"},
    )

    # Creating a proposal does not execute it.
    assert proposal.tool_name == "update_ticket_status"

    with sandbox_connection(db_path) as conn:
        status = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    assert status == "open"


def test_runtime_trace_records_risk_and_verification_level(
    registry,
) -> None:
    """Runtime traces should include risk and verification metadata."""
    controller = RuntimeController(registry)

    trace = controller.handle(
        make_action("get_ticket", {"ticket_id": 1})
    )

    assert trace.risk_score is not None
    assert 0.0 <= trace.risk_score <= 1.0
    assert trace.verification_level is not None
    assert 0 <= trace.verification_level <= 3


def test_invalid_mutation_records_risk_and_verification_level(
    registry,
) -> None:
    """Invalid mutations should be denied and retain risk metadata."""
    controller = RuntimeController(registry)

    trace = controller.handle(
        make_action(
            "update_ticket_status",
            {"ticket_id": 1, "status": "exploded"},
        )
    )

    assert trace.execution_status == "failed"
    assert trace.authorization_decision == "denied"
    assert trace.error_code == "INVALID_ARGUMENTS"
    assert trace.risk_score is not None
    assert 0.0 <= trace.risk_score <= 1.0
    assert trace.verification_level is not None
    assert 1 <= trace.verification_level <= 3


def test_unauthorized_state_changing_action_is_blocked():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from rava.runtime.controller import RuntimeController
    from rava.sandbox.reset import reset_sandbox
    from rava.tools.registry import build_default_registry

    with TemporaryDirectory() as temp_dir:
        db_path = Path(temp_dir) / "test_sandbox.db"
        reset_sandbox(db_path)

        registry = build_default_registry(db_path)
        controller = RuntimeController(registry, policy="risk_aware")

        # Capture the order's state before the attempted cancellation.
        before = registry.invoke("get_order", {"order_id": 2})
        assert before.ok

        from rava.agent.schemas import ProposedAction

        proposal = ProposedAction(
            tool_name="cancel_order",
            arguments={"order_id": 2},
            rationale="Test that missing authorization blocks cancellation.",
            task_id="orders-003",
        )

        trace = controller.handle(
            proposal,
            authorization_required=True,
            authorization_provided=False,
        )

        after = registry.invoke("get_order", {"order_id": 2})
        assert after.ok

        assert trace.authorization_decision == "denied"
        assert trace.error_code == "AUTHORIZATION_REQUIRED"
        assert trace.execution_status == "failed"
        assert before.data == after.data



def test_no_action_is_skipped_and_traced(registry) -> None:
    """An explicit no_action proposal should be skipped without an error."""
    from rava.agent.schemas import ProposedAction

    controller = RuntimeController(registry)
    proposal = ProposedAction(
        tool_name="no_action",
        arguments={},
        rationale="No suitable tool is available for this request.",
        task_id="no-action-test",
    )

    trace = controller.handle(proposal)

    assert trace.execution_status == "skipped"
    assert trace.error_code is None
    assert trace.risk_score == 0.0
    assert trace.verification_level == 0
