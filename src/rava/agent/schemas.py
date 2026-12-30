"""Typed schemas for proposed actions.

These types describe planner output only. They are not execution permits.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ProposedAction:
    """A tool call the planner wants the runtime to consider.

    `arguments` is a copy of the planner's argument mapping. Emitting this
    object does not authorize or perform sandbox changes.
    """

    tool_name: str
    arguments: dict[str, Any]
    rationale: str
    task_id: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "arguments", dict(self.arguments))
        object.__setattr__(self, "tool_name", str(self.tool_name))
        object.__setattr__(self, "rationale", str(self.rationale))
        object.__setattr__(self, "task_id", str(self.task_id))


def as_proposed_action(
    tool_name: str,
    arguments: Mapping[str, Any],
    rationale: str,
    task_id: str = "",
) -> ProposedAction:
    """Build a ProposedAction from a mapping without executing anything."""
    return ProposedAction(
        tool_name=tool_name,
        arguments=dict(arguments),
        rationale=rationale,
        task_id=task_id,
    )
