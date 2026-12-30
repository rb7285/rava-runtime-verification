"""Planner-backend protocol. Live LLM clients are not implemented in Stage 2A."""

from __future__ import annotations

from typing import Protocol

from rava.agent.schemas import ProposedAction


class PlannerBackend(Protocol):
    """Anything that can propose actions without executing them."""

    def propose(self, task_id: str) -> list[ProposedAction]:
        """Return one or more proposed tool calls."""

    def example_proposals(self) -> list[ProposedAction]:
        """Return deterministic examples used in tests and demos."""
