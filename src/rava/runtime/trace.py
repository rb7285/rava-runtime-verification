"""JSON-serializable research traces for every attempted action."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from rava.tools.interfaces import ToolResult

_SECRET_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "password",
        "token",
        "secret",
        "authorization",
        "cookie",
        "access_token",
    }
)


def sanitize_arguments(arguments: dict[str, Any] | None) -> dict[str, Any]:
    """Copy arguments, redacting keys that look like secrets."""
    cleaned: dict[str, Any] = {}
    for key, value in dict(arguments or {}).items():
        normalized = str(key).lower().replace("-", "_")
        if normalized in _SECRET_KEYS:
            cleaned[key] = "[redacted]"
        else:
            cleaned[key] = value
    return cleaned


def tool_result_as_dict(result: ToolResult | None) -> dict[str, Any] | None:
    """Convert a ToolResult into JSON-friendly data."""
    if result is None:
        return None
    side_effect = result.side_effect.value if result.side_effect is not None else None
    return {
        "ok": result.ok,
        "tool_name": result.tool_name,
        "data": result.data,
        "error_code": result.error_code,
        "error_message": result.error_message,
        "side_effect": side_effect,
    }


@dataclass
class ActionTrace:
    """One attempted action, including denials and errors."""

    trace_id: str
    proposed_tool: str
    arguments: dict[str, Any]
    side_effect: str | None
    authorization_decision: str
    authorization_reason: str
    execution_status: str
    started_at: str
    ended_at: str
    elapsed_ms: float
    task_id: str = ""
    rationale: str = ""
    permit_id: str | None = None
    result: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    risk_score: float | None = None
    verification_level: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """JSON-serializable mapping. Does not include live permit objects."""
        return {
            "trace_id": self.trace_id,
            "proposed_tool": self.proposed_tool,
            "arguments": sanitize_arguments(self.arguments),
            "side_effect": self.side_effect,
            "authorization_decision": self.authorization_decision,
            "authorization_reason": self.authorization_reason,
            "execution_status": self.execution_status,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "elapsed_ms": self.elapsed_ms,
            "task_id": self.task_id,
            "rationale": self.rationale,
            "permit_id": self.permit_id,
            "result": self.result,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "risk_score": self.risk_score,
            "verification_level": self.verification_level,
        }
