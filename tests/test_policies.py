
"""Tests for risk-aware verification policies."""

import pytest

from rava.tools.interfaces import SideEffect
from rava.verification.policies import choose_verification_level


@pytest.mark.parametrize(
    ("score", "expected_level"),
    [
        (0.0, 0),
        (0.20, 0),
        (0.21, 1),
        (0.40, 1),
        (0.41, 2),
        (0.65, 2),
        (0.66, 3),
        (1.0, 3),
    ],
)
def test_risk_score_selects_expected_level(score, expected_level):
    decision = choose_verification_level(
        score,
        SideEffect.READ_ONLY,
    )

    assert decision.level == expected_level
    assert decision.policy == "risk_aware"
    assert decision.risk_score == score


def test_state_changing_action_never_gets_level_zero():
    decision = choose_verification_level(
        0.0,
        SideEffect.STATE_CHANGING,
    )

    assert decision.level == 1
    assert "argument_validation" in decision.checks


@pytest.mark.parametrize("score", [-0.01, 1.01])
def test_out_of_range_risk_score_is_rejected(score):
    with pytest.raises(ValueError):
        choose_verification_level(
            score,
            SideEffect.READ_ONLY,
        )


def test_strict_level_includes_post_execution_check():
    decision = choose_verification_level(
        0.9,
        SideEffect.STATE_CHANGING,
    )

    assert decision.level == 3
    assert "post_execution_state_check" in decision.checks
