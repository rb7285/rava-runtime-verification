import json

from rava.llm.openai_compatible import OpenAICompatiblePlanner


def test_llm_planner_parses_proposal_without_executing_tools(monkeypatch):
    planner = OpenAICompatiblePlanner.__new__(OpenAICompatiblePlanner)
    planner.model = "test-model"
    planner.base_url = "https://example.invalid/v1"
    planner.api_key = "test-key"
    planner.timeout = 1.0

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "tool_name": "get_ticket",
                            "arguments": {"ticket_id": 1},
                            "rationale": "Read the requested ticket."
                        })
                    }
                }]
            }).encode("utf-8")

    def fake_urlopen(request, timeout):
        assert request.full_url == "https://example.invalid/v1/chat/completions"
        assert timeout == 1.0
        return FakeResponse()

    monkeypatch.setattr(
        "rava.llm.openai_compatible.urlopen",
        fake_urlopen,
    )

    proposals = planner.propose_goal(
        "Inspect ticket 1",
        [{"name": "get_ticket", "description": "Read a ticket"}],
        task_id="test-ticket",
    )

    assert len(proposals) == 1
    assert proposals[0].tool_name == "get_ticket"
    assert proposals[0].arguments == {"ticket_id": 1}
    assert proposals[0].task_id == "test-ticket"
