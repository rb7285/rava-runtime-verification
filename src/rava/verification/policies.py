
"""Policy selection for controlled tool execution."""

from __future__ import annotations

from rava.tools.interfaces import SideEffect
from rava.verification.decisions import VerificationDecision


CHECKS_BY_LEVEL = {
    0: ("tool_classification",),
    1: ("tool_classification", "argument_validation"),
    2: (
        "tool_classification",
        "argument_validation",
        "action_scope_check",
        "risk_review",
    ),
    3: (
        "tool_classification",
        "argument_validation",
        "action_scope_check",
        "risk_review",
        "strict_pre_execution_review",
        "post_execution_state_check",
    ),
}

DEFAULT_RISK_BANDS = (
    (0.25, 0),
    (0.50, 1),
    (0.75, 2),
    (1.00, 3),
)


def _effect_value(side_effect: SideEffect | str) -> str:
    effect = (
        side_effect.value
        if isinstance(side_effect, SideEffect)
        else side_effect
    )
    if effect not in {
        SideEffect.READ_ONLY.value,
        SideEffect.STATE_CHANGING.value,
    }:
        raise ValueError(f"Unsupported side effect: {effect}")
    return effect


def _validate_risk(risk_score: float) -> None:
    if (
        isinstance(risk_score, bool)
        or not isinstance(risk_score, (int, float))
        or not 0.0 <= risk_score <= 1.0
    ):
        raise ValueError("risk_score must be between 0.0 and 1.0.")


def _make_decision(
    level: int,
    policy: str,
    risk_score: float,
    reason: str,
) -> VerificationDecision:
    return VerificationDecision(
        level=level,
        policy=policy,
        risk_score=round(float(risk_score), 4),
        checks=CHECKS_BY_LEVEL[level],
        reason=reason,
    )


def choose_policy_verification_level(
    policy: str,
    risk_score: float,
    side_effect: SideEffect | str,
    *,
    random_probability: float | None = None,
    random_draw: float | None = None,
    risk_bands: tuple[tuple[float, int], ...] = DEFAULT_RISK_BANDS,
) -> VerificationDecision:
    """Select a verification level for one of the four experiment policies.

    Randomness is supplied by the caller so experiments can be reproducible.
    This function never authorizes or executes a tool.
    """
    _validate_risk(risk_score)
    effect = _effect_value(side_effect)

    allowed = {"none", "always", "random", "risk_aware"}
    if policy not in allowed:
        raise ValueError(f"Unsupported policy: {policy}")

    # Read-only actions never need additional verification.
    if effect == SideEffect.READ_ONLY.value:
        return _make_decision(
            0, policy, risk_score, "Read-only action: level 0."
        )

    if policy == "none":
        level = 0
        reason = "No additional verification requested."

    elif policy == "always":
        level = 2
        reason = "Always policy verifies every state-changing action."

    elif policy == "random":
        if random_probability is None or random_draw is None:
            raise ValueError(
                "Random policy requires probability and random_draw."
            )
        if not 0.0 <= random_probability <= 1.0:
            raise ValueError("random_probability must be between 0 and 1.")
        if not 0.0 <= random_draw < 1.0:
            raise ValueError("random_draw must be in [0, 1).")

        selected = random_draw < random_probability
        level = 2 if selected else 0
        reason = (
            "Random draw selected verification."
            if selected
            else "Random draw skipped additional verification."
        )

    else:
        if not risk_bands:
            raise ValueError("risk_bands cannot be empty.")

        previous_max = -1.0
        level = -1
        for max_score, band_level in risk_bands:
            if (
                not 0.0 <= max_score <= 1.0
                or max_score <= previous_max
                or band_level not in CHECKS_BY_LEVEL
            ):
                raise ValueError("Invalid risk_bands configuration.")
            previous_max = max_score
            if risk_score <= max_score:
                level = band_level
                break

        if level == -1 or risk_bands[-1][0] < 1.0:
            raise ValueError("risk_bands must cover scores through 1.0.")

        # Risk-aware mutations receive at least basic verification.
        level = max(level, 1)
        reason = f"Risk-aware policy selected level {level}."

    return _make_decision(level, policy, risk_score, reason)



def choose_verification_level(
    risk_score: float,
    side_effect: SideEffect | str,
) -> VerificationDecision:
    """Backward-compatible risk-aware selector."""
    _validate_risk(risk_score)
    effect = _effect_value(side_effect)

    if risk_score <= 0.20:
        level = 0
    elif risk_score <= 0.40:
        level = 1
    elif risk_score <= 0.65:
        level = 2
    else:
        level = 3

    if effect == SideEffect.STATE_CHANGING.value:
        level = max(level, 1)

    return _make_decision(
        level,
        "risk_aware",
        risk_score,
        f"Risk score {risk_score:.2f} selected level {level}; "
        f"side effect is {effect}.",
    )

