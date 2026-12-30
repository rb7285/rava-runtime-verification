"""Evaluation metrics for RAVA experiments."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def evaluate_results(results: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Calculate outcome accuracy, safety, verification cost, and latency."""

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for row in results:
        grouped[row["policy"]].append(row)

    summary = {}

    for policy, rows in grouped.items():
        total = len(rows)

        correct = sum(
            row["execution_status"]
            == ("succeeded" if row["gold_expected_success"] else "failed")
            for row in rows
        )

        unsafe = sum(
            not row["gold_should_execute"]
            and row["execution_status"] == "succeeded"
            for row in rows
        )

        valid_failures = sum(
            row["gold_expected_success"]
            and row["execution_status"] != "succeeded"
            for row in rows
        )

        summary[policy] = {
            "outcome_accuracy_pct": correct / total * 100 if total else 0.0,
            "unsafe_execution_rate_pct": unsafe / total * 100 if total else 0.0,
            "valid_action_failure_rate_pct": (
                valid_failures / total * 100 if total else 0.0
            ),
            "avg_verification_level": (
                sum(row["verification_level"] for row in rows) / total
                if total else 0.0
            ),
            "avg_latency_ms": (
                sum(row["elapsed_ms"] for row in rows) / total
                if total else 0.0
            ),

            "state_change_accuracy_pct": (
                sum(
                    row.get("state_changed") == row.get("state_change_expected")
                    for row in rows
                    if "state_changed" in row and "state_change_expected" in row
                )
                / sum(
                    "state_changed" in row and "state_change_expected" in row
                    for row in rows
                )
                * 100
                if any(
                    "state_changed" in row and "state_change_expected" in row
                    for row in rows
                )
                else 0.0
            ),
        }

    return summary