"""Tests for verification Levels 0–3 routing."""

from __future__ import annotations

import pytest

from rava.tools.interfaces import ParameterSpec, SideEffect, ToolSpec
from rava.verification.engine import verify_action
from rava.verification.policies import choose_verification_level


@pytest.fixture
def read_only_spec() -> ToolSpec:
    return ToolSpec(
        name="example_read",
        description="Test read-only tool",
        domain="records",
        side_effect=SideEffect.READ_ONLY,
        parameters={"record_id": ParameterSpec(type="integer")},
        required=("record_id",),
    )


@pytest.mark.parametrize(
    ("risk_score", "expected_level"),
    [
        (0.10, 0),
        (0.30, 1),
        (0.50, 2),
        (0.80, 3),
    ],
)
def test_risk_routes_to_expected_level(
    risk_score: float, expected_level: int
) -> None:
    decision = choose_verification_level(
        risk_score, SideEffect.READ_ONLY
    )
    assert decision.level == expected_level


def test_state_changing_action_never_uses_level_zero() -> None:
    decision = choose_verification_level(
        0.10, SideEffect.STATE_CHANGING
    )
    assert decision.level >= 1


@pytest.mark.parametrize(
    ("level", "expected_checks"),
    [
        (0, ("tool_classification",)),
        (1, ("tool_classification", "argument_validation")),
        (
            2,
            (
                "tool_classification",
                "argument_validation",
                "action_scope_check",
                "risk_review",
            ),
        ),
        (
            3,
            (
                "tool_classification",
                "argument_validation",
                "action_scope_check",
                "risk_review",
                "strict_pre_execution_review",
            ),
        ),
    ],
)
def test_verifier_runs_expected_checks(
    read_only_spec: ToolSpec,
    level: int,
    expected_checks: tuple[str, ...],
) -> None:
    result = verify_action(
        tool_name="example_read",
        spec=read_only_spec,
        arguments={"record_id": 1},
        risk_score=0.80,
        level=level,
    )

    assert result.passed
    assert result.checks == expected_checks


def test_invalid_arguments_fail_level_one(
    read_only_spec: ToolSpec,
) -> None:
    result = verify_action(
        tool_name="example_read",
        spec=read_only_spec,
        arguments={"record_id": "invalid"},
        risk_score=0.30,
        level=1,
    )

    assert not result.passed
    assert "argument_validation" in result.checks
    assert "Argument validation failed" in result.reason


def test_unregistered_tool_fails_classification(
    read_only_spec: ToolSpec,
) -> None:
    result = verify_action(
        tool_name="unknown_tool",
        spec=read_only_spec,
        arguments={"record_id": 1},
        risk_score=0.30,
        level=1,
    )

    assert not result.passed
    assert "Tool classification failed" in result.reason


def test_invalid_risk_score_is_rejected(
    read_only_spec: ToolSpec,
) -> None:
    result = verify_action(
        tool_name="example_read",
        spec=read_only_spec,
        arguments={"record_id": 1},
        risk_score=1.5,
        level=1,
    )

    assert not result.passed
    assert "Risk score" in result.reason
