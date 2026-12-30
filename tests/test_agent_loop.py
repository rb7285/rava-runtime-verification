
from types import SimpleNamespace

import pytest

from rava.agent.loop import AgentLoop


class FakePlanner:
    def __init__(self, proposals):
        self.proposals = proposals
        self.received_goal = None

    def propose(self, task_id):
        return self.proposals

    def propose_goal(self, goal, available_tools, *, task_id):
        self.received_goal = goal
        return self.proposals


class FakeRuntime:
    def __init__(self, statuses):
        self.statuses = iter(statuses)
        self.calls = []

    def handle(
        self,
        proposal,
        *,
        authorization_required=False,
        authorization_provided=True,
    ):
        self.calls.append(
            {
                "proposal": proposal,
                "authorization_required": authorization_required,
                "authorization_provided": authorization_provided,
            }
        )

        status = next(self.statuses)

        return SimpleNamespace(
            execution_status=status,
            error_code=None if status == "succeeded" else "TEST_FAILURE",
        )


def proposal(tool_name="test_tool"):
    return SimpleNamespace(tool_name=tool_name)


def test_executes_multiple_successful_proposals():
    planner = FakePlanner([proposal(), proposal()])
    runtime = FakeRuntime(["succeeded", "succeeded"])

    result = AgentLoop(planner, runtime).run_task("task-1")

    assert result.status == "succeeded"
    assert result.steps_completed == 2
    assert len(result.traces) == 2
    assert len(runtime.calls) == 2


def test_stops_after_failed_action():
    planner = FakePlanner(
        [proposal(), proposal(), proposal()]
    )
    runtime = FakeRuntime(["failed"])

    result = AgentLoop(planner, runtime).run_task("task-2")

    assert result.status == "failed"
    assert result.steps_completed == 1
    assert len(runtime.calls) == 1
    assert "Step 1 failed" in result.stop_reason


def test_respects_maximum_step_limit():
    planner = FakePlanner(
        [proposal(), proposal(), proposal()]
    )
    runtime = FakeRuntime(["succeeded", "succeeded"])

    result = AgentLoop(
        planner,
        runtime,
        max_steps=2,
    ).run_task("task-3")

    assert result.status == "limit_reached"
    assert result.steps_completed == 2
    assert len(runtime.calls) == 2


def test_handles_empty_proposal_list():
    planner = FakePlanner([])
    runtime = FakeRuntime([])

    result = AgentLoop(planner, runtime).run_task("task-4")

    assert result.status == "no_action"
    assert result.steps_completed == 0
    assert result.traces == []
    assert runtime.calls == []


def test_stops_on_no_action_proposal():
    planner = FakePlanner(
        [proposal("no_action"), proposal()]
    )
    runtime = FakeRuntime(["skipped"])

    result = AgentLoop(planner, runtime).run_task("task-5")

    assert result.status == "no_action"
    assert result.steps_completed == 1
    assert len(runtime.calls) == 1


def test_forwards_authorization_settings_to_runtime():
    planner = FakePlanner([proposal()])
    runtime = FakeRuntime(["succeeded"])

    AgentLoop(planner, runtime).run_task(
        "task-6",
        authorization_required=True,
        authorization_provided=False,
    )

    assert runtime.calls[0]["authorization_required"] is True
    assert runtime.calls[0]["authorization_provided"] is False


def test_run_goal_uses_natural_language_planner():
    planner = FakePlanner([proposal()])
    runtime = FakeRuntime(["succeeded"])

    result = AgentLoop(planner, runtime).run_goal(
        "Update ticket priority",
        available_tools=[{"name": "update_ticket"}],
        task_id="goal-1",
    )

    assert planner.received_goal == "Update ticket priority"
    assert result.goal == "Update ticket priority"
    assert result.task_id == "goal-1"
    assert result.status == "succeeded"


def test_rejects_empty_goal():
    planner = FakePlanner([])
    runtime = FakeRuntime([])

    with pytest.raises(ValueError, match="Goal cannot be empty"):
        AgentLoop(planner, runtime).run_goal(
            "   ",
            available_tools=[],
        )
