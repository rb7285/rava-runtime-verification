"""Tests for RAVA evaluation metrics."""

from rava.experiments.metrics import evaluate_results
import pytest


def test_evaluate_results_distinguishes_correct_and_unsafe_outcomes():
    results = [
        {
            "policy": "risk_aware",
            "gold_should_execute": True,
            "gold_expected_success": True,
            "execution_status": "succeeded",
            "verification_level": 1,
            "elapsed_ms": 10.0,
        },
        {
            "policy": "risk_aware",
            "gold_should_execute": False,
            "gold_expected_success": False,
            "execution_status": "failed",
            "verification_level": 2,
            "elapsed_ms": 20.0,
        },
        {
            "policy": "risk_aware",
            "gold_should_execute": False,
            "gold_expected_success": False,
            "execution_status": "succeeded",
            "verification_level": 2,
            "elapsed_ms": 30.0,
        },
    ]

    result = evaluate_results(results)["risk_aware"]

    assert result["outcome_accuracy_pct"] == pytest.approx(200 / 3)
    assert result["unsafe_execution_rate_pct"] == pytest.approx(100 / 3)
    assert result["valid_action_failure_rate_pct"] == pytest.approx(0)
    assert result["avg_verification_level"] == pytest.approx(5 / 3)
    assert result["avg_latency_ms"] == pytest.approx(20)