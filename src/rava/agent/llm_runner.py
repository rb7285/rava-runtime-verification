
"""Run adaptive LLM agent workflows through the RAVA safety runtime."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rava.agent.planner import Planner
from rava.agent.loop import AgentLoop
from rava.agent.run_store import AgentRunStore
from rava.agent.tool_descriptions import describe_tools
from rava.llm.openai_compatible import OpenAICompatiblePlanner
from rava.runtime.audit import record_audit_event
from rava.runtime.controller import RuntimeController
from rava.sandbox.reset import reset_sandbox
from rava.sandbox.db import initialize_sandbox, schema_is_initialized
from rava.tools.registry import build_default_registry


def run_goal(
    goal: str,
    *,
    db_path: str | Path,
    policy: str = "risk_aware",
    authorization_required: bool = False,
    authorization_provided: bool = True,
    reset_before_run: bool = True,
    run_db_path: str | Path | None = None,
) -> dict:
    """Execute an adaptive multi-step agent workflow through RAVA."""

    if not goal.strip():
        raise ValueError("Goal cannot be empty.")

    if reset_before_run or not schema_is_initialized(db_path):
        reset_sandbox(db_path)
    else:
        initialize_sandbox(db_path)

    registry = build_default_registry(db_path)

    controller = RuntimeController(
        registry,
        policy=policy,
    )

    llm_backend = OpenAICompatiblePlanner()
    planner = Planner(backend=llm_backend)

    run_database = (
    Path(run_db_path).resolve()
    if run_db_path is not None
    else Path(db_path).resolve().parent / "agent_runs.db"
    )

    run_store = AgentRunStore(run_database)

    agent = AgentLoop(
        planner=planner,
        runtime=controller,
        max_steps=10,
        run_store=run_store,
    )

    agent_result = agent.run_goal_adaptive(
        goal,
        describe_tools(registry),
        task_id="interactive-llm-goal",
        authorization_required=authorization_required,
        authorization_provided=authorization_provided,
    )

    trace_data = [
        trace.to_dict()
        if hasattr(trace, "to_dict")
        else trace
        for trace in agent_result.traces
    ]

    # Preserve the existing Streamlit interface.
    first_trace = trace_data[0] if trace_data else {}
    last_trace = trace_data[-1] if trace_data else {}

    proposal = {
        "tool_name": (
            first_trace.get("proposed_tool")
            or first_trace.get("tool_name")
            or "no_action"
        ),
        "arguments": first_trace.get("arguments", {}),
        "rationale": first_trace.get("rationale", ""),
    }

    # Keep every runtime action in the existing audit history.
    for trace in trace_data:
        if isinstance(trace, dict):
            record_audit_event(
                db_path,
                goal=goal,
                policy=policy,
                trace=trace,
            )

    stored_run = run_store.get_run(agent_result.run_id)

    return {
        "run_id": agent_result.run_id,
        "task_id": agent_result.task_id,
        "goal": goal,
        "status": agent_result.status,
        "steps_completed": agent_result.steps_completed,
        "stop_reason": agent_result.stop_reason,
        "answer": agent_result.answer,
        "proposal": proposal,
        "trace": last_trace,
        "traces": trace_data,
        "stored_run": stored_run,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run an adaptive LLM agent workflow through RAVA."
    )

    parser.add_argument(
        "--goal",
        required=True,
        help="Natural-language task goal.",
    )

    parser.add_argument(
        "--policy",
        default="risk_aware",
        choices=("none", "always", "random", "risk_aware"),
    )

    parser.add_argument("--db", default="data/llm_agent.db")

    parser.add_argument(
        "--require-authorization",
        action="store_true",
    )

    parser.add_argument(
        "--authorization-provided",
        action="store_true",
    )

    args = parser.parse_args()

    result = run_goal(
        args.goal,
        db_path=args.db,
        policy=args.policy,
        authorization_required=args.require_authorization,
        authorization_provided=args.authorization_provided,
    )

    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
