
"""Proposal-only planner interface for stub and LLM backends."""

from __future__ import annotations

from typing import Any

from rava.agent.schemas import ProposedAction
from rava.llm.stub import StubPlanner


class Planner:
    """Create action proposals without executing or authorizing them."""

    def __init__(self, backend: Any | None = None) -> None:
        self._backend = backend or StubPlanner()

    @property
    def last_completion_answer(self) -> str | None:
        """Expose the backend's final answer without changing proposal handling."""
        return getattr(self._backend, "last_completion_answer", None)

    def propose(self, task_id: str) -> list[ProposedAction]:
        return self._backend.propose(task_id)

    def propose_goal(
        self,
        goal: str,
        available_tools: list[dict],
        *,
        task_id: str = "llm-goal",
    ) -> list[ProposedAction]:
        method = getattr(self._backend, "propose_goal", None)

        if not callable(method):
            raise TypeError(
                "The configured planner backend does not support "
                "natural-language goals."
            )

        return method(goal, available_tools, task_id=task_id)

    def propose_next(
        self,
        goal: str,
        available_tools: list[dict],
        history: list[dict[str, Any]],
        *,
        task_id: str,
    ) -> ProposedAction | None:
        """
        Request one next action using the previous execution history.

        None means the planner considers the goal complete.
        """

        method = getattr(self._backend, "propose_next", None)

        if not callable(method):
            raise TypeError(
                "The configured planner backend does not support "
                "feedback-driven planning. Implement propose_next()."
            )

        return method(
            goal,
            available_tools,
            history,
            task_id=task_id,
        )

    def example_proposals(self) -> list[ProposedAction]:
        method = getattr(self._backend, "example_proposals", None)

        if not callable(method):
            raise TypeError(
                "The configured backend does not provide example proposals."
            )

        return method()
