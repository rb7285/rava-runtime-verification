
import json

import pytest

from rava.llm.openai_compatible import OpenAICompatiblePlanner


def make_planner():
    planner = OpenAICompatiblePlanner.__new__(
        OpenAICompatiblePlanner
    )
    planner.model = "test-model"
    planner.base_url = "https://example.invalid/v1"
    planner.api_key = "test-key"
    planner.timeout = 1.0
    return planner


class FakeResponse:
    def __init__(self, content):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps({
            "choices": [{
                "message": {
                    "content": json.dumps(self.content)
                }
            }]
        }).encode("utf-8")


def mock_response(monkeypatch, content):
    monkeypatch.setattr(
        "rava.llm.openai_compatible.urlopen",
        lambda request, timeout: FakeResponse(content),
    )


def test_proposes_next_action_from_history(monkeypatch):
    planner = make_planner()

    mock_response(monkeypatch, {
        "done": False,
        "tool_name": "get_ticket",
        "arguments": {"ticket_id": 1},
        "rationale": "Inspect the ticket before updating it.",
    })

    result = planner.propose_next(
        "Resolve ticket 1",
        [{"name": "get_ticket"}],
        [{"execution_status": "succeeded"}],
        task_id="adaptive-1",
    )

    assert result.tool_name == "get_ticket"
    assert result.arguments == {"ticket_id": 1}
    assert result.task_id == "adaptive-1"


def test_returns_none_when_goal_is_complete(monkeypatch):
    planner = make_planner()

    mock_response(monkeypatch, {
        "done": True,
        "rationale": "The requested task is complete.",
    })

    result = planner.propose_next(
        "Inspect ticket 1",
        [{"name": "get_ticket"}],
        [],
        task_id="adaptive-2",
    )

    assert result is None


def test_rejects_unavailable_tool(monkeypatch):
    planner = make_planner()

    mock_response(monkeypatch, {
        "done": False,
        "tool_name": "delete_everything",
        "arguments": {},
        "rationale": "Invalid proposal.",
    })

    with pytest.raises(ValueError, match="unavailable tool"):
        planner.propose_next(
            "Inspect ticket 1",
            [{"name": "get_ticket"}],
            [],
            task_id="adaptive-3",
        )


def test_rejects_invalid_done_field(monkeypatch):
    planner = make_planner()

    mock_response(monkeypatch, {
        "done": "yes",
        "rationale": "Invalid response.",
    })

    with pytest.raises(ValueError, match="'done' must be a boolean"):
        planner.propose_next(
            "Inspect ticket 1",
            [{"name": "get_ticket"}],
            [],
            task_id="adaptive-4",
        )
