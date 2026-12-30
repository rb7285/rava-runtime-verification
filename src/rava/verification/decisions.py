
"""Structured decisions for verification of proposed actions."""

from dataclasses import dataclass


@dataclass(frozen=True)
class VerificationDecision:
    """Explainable decision about the verification depth for an action."""

    level: int
    policy: str
    risk_score: float
    checks: tuple[str, ...]
    reason: str
