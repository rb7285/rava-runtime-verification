
from types import SimpleNamespace

from rava.agent.loop import AgentLoop
from rava.agent.schemas import ProposedAction


class FakeAdaptivePlanner:
    def __init__(self, proposals):
        self.proposals = iter(proposals)
        self.received_history = []

    def propose_next(
        self,
        goal,
        available_tools,
        history,
        *,
        task_id,
    ):
        self.received_history.append({
            "goal": goal,
            "history": [dict(item) for item in history],
            "task_id": task_id,
        })
        return next(self.proposals)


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
        self.calls.append(proposal)

        status = next(self.statuses)

        return SimpleNamespace(
            trace_id=f"trace-{len(self.calls)}",
            proposed_tool=proposal.tool_name,
            arguments=proposal.arguments,
            execution_status=status,
            authorization_decision="authorized",
            risk_score=0.2,
            verification_level=1,
            result={
                "ok": status == "succeeded",
                "data": {"step": len(self.calls)},
            },
            error_code=None if status == "succeeded" else "TEST_FAILURE",
            error_message=None if status == "succeeded" else "Simulated failure",
        )


def make_proposal(tool_name, arguments=None):
    return ProposedAction(
        tool_name=tool_name,
        arguments=arguments or {},
        rationale="Test proposal",
        task_id="adaptive-test",
    )


def test_adaptive_loop_uses_previous_execution_history():
    planner = FakeAdaptivePlanner([
        make_proposal("get_ticket", {"ticket_id": 1}),
        make_proposal(
            "update_ticket_status",
            {"ticket_id": 1, "status": "closed"},
        ),
        None,
    ])

    runtime = FakeRuntime(["succeeded", "succeeded"])

    result = AgentLoop(planner, runtime).run_goal_adaptive(
        "Inspect and close ticket 1",
        available_tools=[
            {"name": "get_ticket"},
            {"name": "update_ticket_status"},
        ],
        task_id="adaptive-1",
    )

    assert result.status == "succeeded"
    assert result.steps_completed == 2
    assert len(runtime.calls) == 2

    second_history = planner.received_history[1]["history"]

    assert len(second_history) == 1
    assert second_history[0]["proposed_tool"] == "get_ticket"
    assert second_history[0]["execution_status"] == "succeeded"


def test_adaptive_loop_stops_after_execution_failure():
    planner = FakeAdaptivePlanner([
        make_proposal("update_ticket_status"),
        make_proposal("get_ticket"),
    ])

    runtime = FakeRuntime(["failed"])

    result = AgentLoop(planner, runtime).run_goal_adaptive(
        "Update ticket",
        available_tools=[{"name": "update_ticket_status"}],
        task_id="adaptive-2",
    )

    assert result.status == "failed"
    assert result.steps_completed == 1
    assert len(runtime.calls) == 1
    assert len(planner.received_history) == 1


def test_adaptive_loop_stops_when_planner_declares_completion():
    planner = FakeAdaptivePlanner([None])
    runtime = FakeRuntime([])

    result = AgentLoop(planner, runtime).run_goal_adaptive(
        "Inspect ticket",
        available_tools=[{"name": "get_ticket"}],
        task_id="adaptive-3",
    )

    assert result.status == "succeeded"
    assert result.steps_completed == 0
    assert len(runtime.calls) == 0


def test_adaptive_loop_respects_maximum_steps():
    planner = FakeAdaptivePlanner([
        make_proposal("get_ticket"),
        make_proposal("get_ticket"),
    ])

    runtime = FakeRuntime(["succeeded", "succeeded"])

    result = AgentLoop(
        planner,
        runtime,
        max_steps=2,
    ).run_goal_adaptive(
        "Inspect tickets",
        available_tools=[{"name": "get_ticket"}],
        task_id="adaptive-4",
    )

    assert result.status == "limit_reached"
    assert result.steps_completed == 2
    assert len(runtime.calls) == 2
