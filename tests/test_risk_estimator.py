
"""Tests for deterministic risk scoring."""

import pytest

from rava.risk.estimator import score_features
from rava.risk.features import RiskFeatures


def test_risk_score_is_zero_for_zero_features():
    features = RiskFeatures(
        state_change=0.0,
        domain_sensitivity=0.0,
        action_impact=0.0,
        irreversibility=0.0,
        argument_sensitivity=0.0,
    )

    assert score_features(features) == 0.0


def test_risk_score_is_one_for_maximum_features():
    features = RiskFeatures(
        state_change=1.0,
        domain_sensitivity=1.0,
        action_impact=1.0,
        irreversibility=1.0,
        argument_sensitivity=1.0,
    )

    assert score_features(features) == 1.0


def test_risk_score_is_deterministic():
    features = RiskFeatures(
        state_change=1.0,
        domain_sensitivity=0.5,
        action_impact=0.8,
        irreversibility=0.9,
        argument_sensitivity=0.0,
    )

    assert score_features(features) == score_features(features)


def test_out_of_range_features_are_rejected():
    features = RiskFeatures(
        state_change=2.0,
        domain_sensitivity=0.5,
        action_impact=0.5,
        irreversibility=0.5,
        argument_sensitivity=0.0,
    )

    with pytest.raises(ValueError):
        score_features(features)
