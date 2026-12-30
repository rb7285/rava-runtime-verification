
"""Deterministic, interpretable risk features for proposed tool actions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

from rava.tools.interfaces import SideEffect, ToolSpec


@dataclass(frozen=True)
class RiskFeatures:
    """Normalized features used by the initial heuristic risk estimator."""

    state_change: float
    domain_sensitivity: float
    action_impact: float
    irreversibility: float
    argument_sensitivity: float

    def to_dict(self) -> dict[str, float]:
        """Return features as a serializable dictionary."""
        return asdict(self)


_DOMAIN_WEIGHTS = {
    "tickets": 0.25,
    "records": 0.45,
    "scheduling": 0.50,
    "orders": 0.80,
}

_HIGH_IMPACT_TERMS = (
    "delete",
    "remove",
    "cancel",
    "close",
    "transfer",
    "submit",
    "place_order",
    "update",
    "create",
    "book",
)

_HARD_TO_REVERSE_TERMS = (
    "delete",
    "remove",
    "cancel_order",
    "place_order",
    "transfer",
    "submit",
)

_SENSITIVE_ARGUMENT_TERMS = (
    "password",
    "token",
    "secret",
    "email",
    "address",
    "payment",
    "customer",
    "personal",
)


def extract_risk_features(
    spec: ToolSpec | None,
    arguments: Mapping[str, Any] | None,
    *,
    argument_valid: bool = True,
) -> RiskFeatures:
    """Extract deterministic risk features without executing a tool.

    Unknown tools receive conservative domain and impact estimates.
    Invalid arguments increase the estimated risk. This function never
    authorizes, invokes, or modifies a tool.
    """
    if spec is None:
        return RiskFeatures(
            state_change=1.0,
            domain_sensitivity=0.75,
            action_impact=1.0,
            irreversibility=0.75,
            argument_sensitivity=0.5,
        )

    name = spec.name.lower()
    description = spec.description.lower()
    action_text = f"{name} {description}"
    args = dict(arguments or {})

    state_change = (
        1.0
        if spec.side_effect is SideEffect.STATE_CHANGING
        else 0.0
    )

    domain_sensitivity = _DOMAIN_WEIGHTS.get(
        spec.domain.lower(),
        0.50,
    )

    impact_matches = sum(
        term in name for term in _HIGH_IMPACT_TERMS
    )
    action_impact = min(1.0, impact_matches / 2.0)

    if state_change == 1.0:
        action_impact = max(action_impact, 0.40)

    irreversibility = max(
        (
            0.90
            for term in _HARD_TO_REVERSE_TERMS
            if term in name
        ),
        default=0.20 if state_change else 0.0,
    )

    normalized_keys = [
        str(key).lower().replace("-", "_")
        for key in args
    ]
    sensitive_count = sum(
        any(term in key for term in _SENSITIVE_ARGUMENT_TERMS)
        for key in normalized_keys
    )
    argument_sensitivity = min(1.0, sensitive_count / 2.0)

    if not argument_valid:
        argument_sensitivity = max(argument_sensitivity, 0.75)

    # The description is deliberately available for future refinements.
    # Current impact and reversibility rules use tool names for consistency.
    _ = action_text

    return RiskFeatures(
        state_change=state_change,
        domain_sensitivity=domain_sensitivity,
        action_impact=action_impact,
        irreversibility=irreversibility,
        argument_sensitivity=argument_sensitivity,
    )
