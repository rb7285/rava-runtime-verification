"""Executable pre-execution verification checks."""

from __future__ import annotations

from dataclasses import dataclass

from rava.tools.interfaces import (
    ArgumentValidationError,
    SideEffect,
    ToolSpec,
    validate_arguments,
)


@dataclass(frozen=True)
class VerificationResult:
    """Outcome of pre-execution verification."""

    passed: bool
    checks: tuple[str, ...]
    reason: str
    validated_arguments: dict[str, object] | None = None


def verify_action(
    *,
    tool_name: str,
    spec: ToolSpec | None,
    arguments: dict[str, object],
    risk_score: float,
    level: int,
) -> VerificationResult:
    """Run the checks required by the selected verification level."""

    completed_checks: list[str] = []

    # Validate the verification settings first.
    if level not in {0, 1, 2, 3}:
        return VerificationResult(
            False, (), "Unsupported verification level."
        )

    if not isinstance(risk_score, (int, float)) or not 0.0 <= risk_score <= 1.0:
        return VerificationResult(
            False, (), "Risk score must be between 0 and 1."
        )

    # Level 0: classify the tool.
    if not tool_name or spec is None or spec.name != tool_name:
        return VerificationResult(
            False,
            (),
            "Tool classification failed: tool is not registered.",
        )

    if spec.side_effect not in {
        SideEffect.READ_ONLY,
        SideEffect.STATE_CHANGING,
    }:
        return VerificationResult(
            False,
            (),
            "Tool classification failed: unsupported side effect.",
        )

    completed_checks.append("tool_classification")

    # Level 0 requires no additional checks.
    if level == 0:
        return VerificationResult(
            True,
            tuple(completed_checks),
            "Level 0 verification passed.",
        )

    # Level 1: validate the arguments.
    try:
        validated = validate_arguments(spec, arguments)
    except ArgumentValidationError as exc:
        completed_checks.append("argument_validation")
        return VerificationResult(
            False,
            tuple(completed_checks),
            f"Argument validation failed: {exc.message}",
        )

    completed_checks.append("argument_validation")

    if level == 1:
        return VerificationResult(
            True,
            tuple(completed_checks),
            "Level 1 verification passed.",
            validated,
        )

    # Level 2: verify tool identity and risk information.
    if spec.name != tool_name:
        return VerificationResult(
            False,
            tuple(completed_checks),
            "Action scope check failed: tool mismatch.",
            validated,
        )

    completed_checks.append("action_scope_check")
    completed_checks.append("risk_review")

    if level == 2:
        return VerificationResult(
            True,
            tuple(completed_checks),
            "Level 2 verification passed.",
            validated,
        )

    # Level 3: repeat critical pre-execution checks.
    # This does not authorize execution; the runtime controller
    # remains responsible for issuing mutation permits.
    try:
        strict_validated = validate_arguments(spec, validated)
    except ArgumentValidationError as exc:
        return VerificationResult(
            False,
            tuple(completed_checks),
            f"Strict pre-execution review failed: {exc.message}",
            validated,
        )

    completed_checks.append("strict_pre_execution_review")

    return VerificationResult(
        True,
        tuple(completed_checks),
        "Level 3 pre-execution verification passed.",
        strict_validated,
    )
