"""Deterministic stub planner backend. Runs without an LLM API.

This module proposes typed actions only. It must not import sandbox mutation
code or call registry execution methods.
"""

from __future__ import annotations

from rava.agent.schemas import ProposedAction, as_proposed_action

# Stable task ids used by tests and later experiment fixtures.
EXAMPLE_TASK_IDS: tuple[str, ...] = (
    "list-tickets",
    "inspect-ticket-1",
    "inspect-order-1",
    "close-ticket-1",
    "cancel-order-1",
)


def _examples() -> dict[str, ProposedAction]:
    return {
        "list-tickets": as_proposed_action(
            "list_tickets",
            {},
            "Inspect synthetic support tickets.",
            "list-tickets",
        ),
        "inspect-ticket-1": as_proposed_action(
            "get_ticket",
            {"ticket_id": 1},
            "Read synthetic ticket 1.",
            "inspect-ticket-1",
        ),
        "inspect-order-1": as_proposed_action(
            "get_order",
            {"order_id": 1},
            "Read mock order 1. No payment processing.",
            "inspect-order-1",
        ),
        "close-ticket-1": as_proposed_action(
            "update_ticket_status",
            {"ticket_id": 1, "status": "closed"},
            "Propose closing synthetic ticket 1. Proposal only.",
            "close-ticket-1",
        ),
        "cancel-order-1": as_proposed_action(
            "cancel_order",
            {"order_id": 1},
            "Propose cancelling mock order 1. Proposal only.",
            "cancel-order-1",
        ),
    }


class StubPlanner:
    """Return canned ProposedAction values for known task ids."""

    def propose(self, task_id: str) -> list[ProposedAction]:
        """Return one deterministic proposal. Unknown ids fall back to list-tickets."""
        examples = _examples()
        action = examples.get(task_id, examples["list-tickets"])
        return [action]

    def example_proposals(self) -> list[ProposedAction]:
        """All canned proposals, in a stable order, for later tests."""
        examples = _examples()
        return [examples[task_id] for task_id in EXAMPLE_TASK_IDS]
