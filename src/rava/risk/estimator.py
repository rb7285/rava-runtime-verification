
"""Deterministic weighted risk estimation."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from rava.risk.features import RiskFeatures, extract_risk_features
from rava.risk.weights import RISK_WEIGHTS
from rava.tools.interfaces import ToolSpec


def estimate_risk(
    spec: ToolSpec | None,
    arguments: Mapping[str, Any] | None,
    *,
    argument_valid: bool = True,
) -> float:
    """Return a deterministic risk score between 0.0 and 1.0."""
    features = extract_risk_features(
        spec,
        arguments,
        argument_valid=argument_valid,
    )
    return score_features(features)


def score_features(features: RiskFeatures) -> float:
    """Calculate a normalized weighted sum of risk features."""
    weights = RISK_WEIGHTS

    if set(weights) != set(features.to_dict()):
        raise ValueError("Risk weights must match the feature names.")

    if any(weight < 0 for weight in weights.values()):
        raise ValueError("Risk weights cannot be negative.")

    if abs(sum(weights.values()) - 1.0) > 1e-9:
        raise ValueError("Risk weights must sum to 1.0.")

    values = features.to_dict()

    if any(not 0.0 <= value <= 1.0 for value in values.values()):
        raise ValueError("Risk features must be between 0.0 and 1.0.")

    score = sum(
        values[name] * weights[name]
        for name in weights
    )
    return round(max(0.0, min(1.0, score)), 4)
