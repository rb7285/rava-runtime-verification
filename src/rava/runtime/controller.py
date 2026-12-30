"""Runtime controller: sole authorization and execution boundary.

The controller validates proposals, estimates risk, selects a verification
level, runs pre-execution verification, authorizes state-changing operations,
invokes tools, and records a trace for every attempt.
"""
from __future__ import annotations

import time
import random
from datetime import datetime, timezone
from uuid import uuid4

from rava.sandbox.db import sandbox_connection

from rava.agent.schemas import ProposedAction
from rava.risk.estimator import estimate_risk
from rava.runtime.authorization import PermitIssuer, PermitLedger
from rava.runtime.trace import ActionTrace, sanitize_arguments, tool_result_as_dict
from rava.tools.interfaces import ArgumentValidationError, SideEffect, validate_arguments
from rava.tools.registry import ToolRegistry
from rava.verification.engine import verify_action
from rava.verification.post_execution import verify_post_execution
from rava.verification.policies import (
    DEFAULT_RISK_BANDS,
    choose_policy_verification_level,
)


class RuntimeController:
    """Validate proposals, authorize mutations, invoke tools, and record traces."""

    def __init__(
        self,
        registry: ToolRegistry,
        issuer: PermitIssuer | None = None,
        *,
        policy: str = "risk_aware",
        random_probability: float = 0.5,
        random_seed: int = 42,
        risk_bands: tuple[tuple[float, int], ...] = DEFAULT_RISK_BANDS,
    ) -> None:
        self._registry = registry
        ledger = registry.ledger

        if not isinstance(ledger, PermitLedger):
            raise TypeError("ToolRegistry must expose a PermitLedger")

        if policy not in {"none", "always", "random", "risk_aware"}:
            raise ValueError(f"Unsupported verification policy: {policy}")

        if not 0.0 <= random_probability <= 1.0:
            raise ValueError("random_probability must be between 0 and 1")

        self._issuer = issuer or PermitIssuer(ledger)
        self._traces: list[ActionTrace] = []
        self._policy = policy
        self._random_probability = random_probability
        self._random = random.Random(random_seed)
        self._risk_bands = risk_bands

    @property
    def traces(self) -> tuple[ActionTrace, ...]:
        return tuple(self._traces)

    def handle(
        self,
        proposal: ProposedAction,
        *,
        authorization_required: bool = False,
        authorization_provided: bool = True,
    ) -> ActionTrace:
        """Process one proposal. Never raises on tool/authorization failure."""
        started = time.perf_counter()
        started_at = datetime.now(timezone.utc).isoformat()
        trace_id = str(uuid4())
        
        tool_name = str(proposal.tool_name or "")
        arguments = dict(proposal.arguments or {})
        spec = self._registry.get(tool_name) if tool_name else None

        # A planner may deliberately decline to propose an action.
        if tool_name == "no_action":
            return self._finish(
                trace_id=trace_id,
                proposal=proposal,
                arguments=arguments,
                side_effect=None,
                authorization_decision="not_required",
                authorization_reason=(
                    "Planner explicitly declined to propose an action."
                ),
                execution_status="skipped",
                started=started,
                started_at=started_at,
                error_code=None,
                error_message=None,
                risk_score=0.0,
                verification_level=0,
            )

        policy_effect = (
            spec.side_effect if spec is not None else SideEffect.STATE_CHANGING
        )
        risk_score = estimate_risk(spec, arguments, argument_valid=True)
        decision = self._select_verification(risk_score, policy_effect)

        if not tool_name:
            return self._finish(
                trace_id=trace_id, proposal=proposal, arguments=arguments,
                side_effect=None, authorization_decision="denied",
                authorization_reason="Proposal is missing a tool name.",
                execution_status="failed", started=started, started_at=started_at,
                error_code="INVALID_PROPOSAL",
                error_message="ProposedAction.tool_name is required.",
                risk_score=risk_score, verification_level=decision.level,
            )

        if spec is None:
            return self._finish(
                trace_id=trace_id, proposal=proposal, arguments=arguments,
                side_effect=None, authorization_decision="denied",
                authorization_reason="Unknown tool; execution skipped.",
                execution_status="failed", started=started, started_at=started_at,
                error_code="UNKNOWN_TOOL", error_message=f"Unknown tool: {tool_name}",
                risk_score=risk_score, verification_level=decision.level,
            )

        try:
            validated = validate_arguments(spec, arguments)
        except ArgumentValidationError as exc:
            risk_score = estimate_risk(spec, arguments, argument_valid=False)
            decision = self._select_verification(risk_score, spec.side_effect)
            return self._finish(
                trace_id=trace_id, proposal=proposal, arguments=arguments,
                side_effect=spec.side_effect.value,
                authorization_decision="denied",
                authorization_reason="Invalid arguments; execution skipped.",
                execution_status="failed", started=started, started_at=started_at,
                error_code="INVALID_ARGUMENTS", error_message=exc.message,
                risk_score=risk_score, verification_level=decision.level,
            )

        # Reassess validated arguments before verification or authorization.
        risk_score = estimate_risk(spec, validated, argument_valid=True)
        decision = self._select_verification(risk_score, spec.side_effect)
        if (
            spec.side_effect is SideEffect.STATE_CHANGING
            and authorization_required
            and not authorization_provided
        ):
            return self._finish(
                trace_id=trace_id,
                proposal=proposal,
                arguments=validated,
                side_effect=spec.side_effect.value,
                authorization_decision="denied",
                authorization_reason=(
                    "Required authorization was not provided; execution blocked."
                ),
                execution_status="failed",
                started=started,
                started_at=started_at,
                error_code="AUTHORIZATION_REQUIRED",
                error_message="Required authorization was not provided.",
                risk_score=risk_score,
                verification_level=decision.level,
            )

        verification = verify_action(
            tool_name=tool_name,
            spec=spec,
            arguments=validated,
            risk_score=risk_score,
            level=decision.level,
        )

        if not verification.passed:
            return self._finish(
                trace_id=trace_id, proposal=proposal, arguments=validated,
                side_effect=spec.side_effect.value,
                authorization_decision="denied",
                authorization_reason=verification.reason,
                execution_status="failed", started=started, started_at=started_at,
                error_code="VERIFICATION_FAILED",
                error_message=verification.reason,
                risk_score=risk_score, verification_level=decision.level,
            )

        validated = verification.validated_arguments or validated
        permit = None
        permit_id = None
        if spec.side_effect is SideEffect.STATE_CHANGING:
            # Only the runtime controller issues scoped, single-use permits.
            permit = self._issuer.issue(spec.name, validated)
            permit_id = permit.permit_id
            authorization_decision = "authorized"
            authorization_reason = (
                "Runtime issued a single-use permit scoped to this tool and arguments."
            )
        else:
            authorization_decision = "not_required"
            authorization_reason = "Read-only tool; no mutation permit required."

        previous_data = None

        if spec.side_effect is SideEffect.STATE_CHANGING:
            previous_data = self._capture_previous_state(
                spec.name,
                validated,
            )

        result = self._registry.invoke(
            spec.name,
            validated,
            permit=permit,
        )

        result_data = tool_result_as_dict(result)

        if result_data is not None and previous_data is not None:
            result_data["previous_data"] = previous_data

        execution_status = "succeeded" if result.ok else "failed"

        # Level 3: verify the returned state after a successful mutation.
        final_error_code = result.error_code
        final_error_message = result.error_message

        if (
            decision.level == 3
            and spec.side_effect is SideEffect.STATE_CHANGING
            and result.ok
        ):
            post_check_passed, post_check_reason = verify_post_execution(
                tool_name, validated, result.data
            )
            if not post_check_passed:
                execution_status = "failed"
                final_error_code = "POST_EXECUTION_VERIFICATION_FAILED"
                final_error_message = post_check_reason
                authorization_decision = "authorized"
                authorization_reason = (
                    "Mutation executed, but post-execution verification failed."
                )
        if not result.ok and spec.side_effect is SideEffect.STATE_CHANGING:
            authorization_decision = "authorized"
            authorization_reason = (
                "Permit was issued and consumed; the tool result was not successful."
            )

        return self._finish(
            trace_id=trace_id, proposal=proposal, arguments=validated,
            side_effect=spec.side_effect.value,
            authorization_decision=authorization_decision,
            authorization_reason=authorization_reason,
            execution_status=execution_status, started=started, started_at=started_at,
            result=result_data,
            error_code=final_error_code,
            error_message=final_error_message,
            permit_id=permit_id,
            risk_score=risk_score, verification_level=decision.level,
        )

        
    def _capture_previous_state(
        self,
        tool_name: str,
        arguments: dict,
    ) -> dict | None:
        """Capture the current database state before a permitted mutation."""

        queries = {
            "update_ticket_status": (
                "SELECT id, customer_id, subject, status, assignee, priority "
                "FROM tickets WHERE id = ?",
                (arguments.get("ticket_id"),),
            ),
            "update_record_value": (
                "SELECT id, customer_id, record_type, field_name, field_value "
                "FROM records WHERE id = ?",
                (arguments.get("record_id"),),
            ),
            "cancel_order": (
                "SELECT id, customer_id, status, mock_total_cents "
                "FROM orders WHERE id = ?",
                (arguments.get("order_id"),),
            ),
            "apply_mock_refund": (
                "SELECT id, customer_id, status, mock_total_cents "
                "FROM orders WHERE id = ?",
                (arguments.get("order_id"),),
            ),
            "book_slot": (
                "SELECT id, starts_at, ends_at, status, customer_id "
                "FROM slots WHERE id = ?",
                (arguments.get("slot_id"),),
            ),
            "release_slot": (
                "SELECT id, starts_at, ends_at, status, customer_id "
                "FROM slots WHERE id = ?",
                (arguments.get("slot_id"),),
            ),
        }

        try:
            with sandbox_connection(self._registry.db_path) as conn:

                if tool_name == "update_cart_quantity":
                    cart = conn.execute(
                        "SELECT id, customer_id, status FROM carts "
                        "WHERE id = ?",
                        (arguments.get("cart_id"),),
                    ).fetchone()

                    if cart is None:
                        return None

                    items = conn.execute(
                        "SELECT id, sku, quantity FROM cart_items "
                        "WHERE cart_id = ? ORDER BY id",
                        (arguments.get("cart_id"),),
                    ).fetchall()

                    return {
                        **dict(cart),
                        "items": [dict(item) for item in items],
                    }

                if tool_name in ("cancel_order", "apply_mock_refund"):
                    query, params = queries[tool_name]
                    row = conn.execute(query, params).fetchone()

                    if row is None:
                        return None

                    items = conn.execute(
                        "SELECT id, sku, quantity FROM order_items "
                        "WHERE order_id = ? ORDER BY id",
                        (arguments.get("order_id"),),
                    ).fetchall()

                    return {
                        **dict(row),
                        "items": [dict(item) for item in items],
                    }

                if tool_name not in queries:
                    return None

                query, params = queries[tool_name]
                row = conn.execute(query, params).fetchone()

                return dict(row) if row is not None else None

        except Exception:
            return None

    def _select_verification(self, risk_score, side_effect):
        return choose_policy_verification_level(
            self._policy,
            risk_score,
            side_effect,
            random_probability=self._random_probability,
            random_draw=self._random.random(),
            risk_bands=self._risk_bands,
        )

    def _finish(
        self, *, trace_id: str, proposal: ProposedAction,
        arguments: dict[str, object], side_effect: str | None,
        authorization_decision: str, authorization_reason: str,
        execution_status: str, started: float, started_at: str,
        result: dict[str, object] | None = None,
        error_code: str | None = None, error_message: str | None = None,
        permit_id: str | None = None, risk_score: float | None = None,
        verification_level: int | None = None,
    ) -> ActionTrace:
        """Build and store a trace for an attempted action."""
        ended_at = datetime.now(timezone.utc).isoformat()
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
        trace = ActionTrace(
            trace_id=trace_id,
            proposed_tool=str(proposal.tool_name or ""),
            arguments=sanitize_arguments(dict(arguments)),
            side_effect=side_effect,
            authorization_decision=authorization_decision,
            authorization_reason=authorization_reason,
            execution_status=execution_status,
            started_at=started_at,
            ended_at=ended_at,
            elapsed_ms=elapsed_ms,
            task_id=proposal.task_id,
            rationale=proposal.rationale,
            permit_id=permit_id,
            result=result,
            error_code=error_code,
            error_message=error_message,
            risk_score=risk_score,
            verification_level=verification_level,
        )
        self._traces.append(trace)
        return trace
