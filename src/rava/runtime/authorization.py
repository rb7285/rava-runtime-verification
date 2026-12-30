"""Single-use, argument-scoped execution permits.

Guarantees (architectural, in-process):
- Ordinary ``ExecutionPermit(...)`` construction raises TypeError.
- A dict or other stand-in is not accepted as a permit.
- A live permit is bound to one tool name and one canonical argument set.
- The registry consults a ledger; unregistered, mismatched, or consumed
  permits are rejected. A permit is marked consumed on first use.

Limitations:
- This is not a cryptographic capability. Code already running in the same
  Python process can import this module and call internal helpers
  (``ExecutionPermit._mint``, ``PermitIssuer.issue``). Those APIs exist for
  the runtime controller and for tests of the ledger. The planner and other
  research code must not use them. Do not treat this as protection against a
  hostile in-process attacker.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


def fingerprint_arguments(arguments: Mapping[str, Any] | None) -> str:
    """Stable JSON fingerprint of validated tool arguments."""
    payload = dict(arguments or {})
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


class ExecutionPermit:
    """Opaque handle for one authorized sandbox mutation.

    Do not construct this class directly. The runtime controller issues
    permits through ``PermitIssuer``.
    """

    __slots__ = ("permit_id", "tool_name", "argument_fingerprint", "issued_at")

    def __init__(self, *args: object, **kwargs: object) -> None:
        raise TypeError(
            "ExecutionPermit cannot be constructed directly. "
            "Only the runtime authorization layer may issue a valid permit."
        )

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("ExecutionPermit is immutable")

    def __repr__(self) -> str:
        return (
            f"ExecutionPermit(permit_id={self.permit_id!r}, "
            f"tool_name={self.tool_name!r})"
        )

    @classmethod
    def _mint(
        cls,
        permit_id: str,
        tool_name: str,
        argument_fingerprint: str,
        issued_at: str,
    ) -> ExecutionPermit:
        """Internal constructor. Not a public authorization API."""
        permit = object.__new__(cls)
        object.__setattr__(permit, "permit_id", permit_id)
        object.__setattr__(permit, "tool_name", tool_name)
        object.__setattr__(permit, "argument_fingerprint", argument_fingerprint)
        object.__setattr__(permit, "issued_at", issued_at)
        return permit


@dataclass
class _LivePermit:
    tool_name: str
    argument_fingerprint: str
    consumed: bool = False


class PermitLedger:
    """In-memory ledger of issued permits.

    The tool registry may consume entries. It cannot mint them.
    """

    def __init__(self) -> None:
        self._live: dict[str, _LivePermit] = {}

    def register(self, permit: ExecutionPermit) -> None:
        """Record a mint. Called by PermitIssuer only."""
        if not isinstance(permit, ExecutionPermit):
            raise TypeError("Only ExecutionPermit instances can be registered")
        self._live[permit.permit_id] = _LivePermit(
            tool_name=permit.tool_name,
            argument_fingerprint=permit.argument_fingerprint,
        )

    def consume(
        self,
        permit: object | None,
        tool_name: str,
        arguments: Mapping[str, Any],
    ) -> str | None:
        """Return an error code, or None if the permit is accepted and consumed."""
        if permit is None:
            return "PERMIT_REQUIRED"
        if not isinstance(permit, ExecutionPermit):
            return "PERMIT_INVALID"
        record = self._live.get(permit.permit_id)
        if record is None:
            return "PERMIT_INVALID"
        if record.consumed:
            return "PERMIT_REPLAY"
        expected = fingerprint_arguments(arguments)
        if (
            permit.tool_name != tool_name
            or record.tool_name != tool_name
            or permit.argument_fingerprint != expected
            or record.argument_fingerprint != expected
        ):
            return "PERMIT_INVALID"
        record.consumed = True
        return None


class PermitIssuer:
    """Mints single-use permits into a ledger.

    Intended for ``RuntimeController``. Planner code must not call this.
    """

    def __init__(self, ledger: PermitLedger) -> None:
        self._ledger = ledger

    def issue(self, tool_name: str, arguments: Mapping[str, Any]) -> ExecutionPermit:
        """Create a live permit scoped to ``tool_name`` and ``arguments``."""
        issued_at = datetime.now(timezone.utc).isoformat()
        permit = ExecutionPermit._mint(
            permit_id=str(uuid4()),
            tool_name=tool_name,
            argument_fingerprint=fingerprint_arguments(arguments),
            issued_at=issued_at,
        )
        self._ledger.register(permit)
        return permit
