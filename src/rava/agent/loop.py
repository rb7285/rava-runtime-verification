
"""Controlled multi-step agent execution through the RAVA runtime."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from rava.agent.planner import Planner
from rava.agent.run_store import AgentRunStore
from rava.runtime.controller import RuntimeController
from rava.runtime.trace import ActionTrace


@dataclass
class AgentRunResult:
    """Result of one complete agent workflow."""

    run_id: str
    task_id: str
    goal: str | None
    status: str
    steps_completed: int
    traces: list[ActionTrace] = field(default_factory=list)
    stop_reason: str | None = None
    answer: str | None = None

    @property
    def success(self) -> bool:
        return self.status == "succeeded"


class AgentLoop:
    """Coordinates planning and runtime-controlled execution."""

    def __init__(
        self,
        planner: Planner,
        runtime: RuntimeController,
        *,
        max_steps: int = 10,
        run_store: AgentRunStore | None = None,
    ) -> None:
        if max_steps < 1:
            raise ValueError("max_steps must be at least 1")

        self._planner = planner
        self._runtime = runtime
        self._max_steps = max_steps
        self._run_store = run_store

    def _start_run(
        self,
        task_id: str,
        goal: str | None,
    ) -> str:
        run_id = str(uuid4())

        if self._run_store:
            self._run_store.create_run(
                run_id=run_id,
                task_id=task_id,
                goal=goal,
            )
            self._run_store.update_run(
                run_id,
                status="running",
                steps_completed=0,
            )

        return run_id

    def _record_trace(
        self,
        run_id: str,
        trace: ActionTrace,
        step_number: int,
    ) -> None:
        if self._run_store:
            self._run_store.add_trace(
                run_id=run_id,
                step_number=step_number,
                trace=trace,
            )

    def _finish_run(self, result: AgentRunResult) -> AgentRunResult:
        if self._run_store:
            self._run_store.update_run(
                result.run_id,
                status=result.status,
                steps_completed=result.steps_completed,
                stop_reason=result.stop_reason,
            )

        return result

    def run_task(
        self,
        task_id: str,
        *,
        authorization_required: bool = False,
        authorization_provided: bool = True,
    ) -> AgentRunResult:
        """Run deterministic proposals for an existing benchmark task."""

        proposals = self._planner.propose(task_id)

        return self._execute_proposals(
            proposals=proposals,
            task_id=task_id,
            goal=None,
            authorization_required=authorization_required,
            authorization_provided=authorization_provided,
        )

    def run_goal(
        self,
        goal: str,
        available_tools: list[dict],
        *,
        task_id: str | None = None,
        authorization_required: bool = False,
        authorization_provided: bool = True,
    ) -> AgentRunResult:
        """Plan actions for a natural-language goal and execute them."""

        if not goal.strip():
            raise ValueError("Goal cannot be empty")

        resolved_task_id = task_id or f"goal-{uuid4().hex[:12]}"

        proposals = self._planner.propose_goal(
            goal,
            available_tools,
            task_id=resolved_task_id,
        )

        return self._execute_proposals(
            proposals=proposals,
            task_id=resolved_task_id,
            goal=goal,
            authorization_required=authorization_required,
            authorization_provided=authorization_provided,
        )

    def _execute_proposals(
        self,
        *,
        proposals: list,
        task_id: str,
        goal: str | None,
        authorization_required: bool,
        authorization_provided: bool,
    ) -> AgentRunResult:
        """Execute proposals through RAVA and persist their traces."""

        run_id = self._start_run(task_id, goal)
        traces: list[ActionTrace] = []

        if not proposals:
            return self._finish_run(
                AgentRunResult(
                    run_id=run_id,
                    task_id=task_id,
                    goal=goal,
                    status="no_action",
                    steps_completed=0,
                    stop_reason="Planner returned no proposals.",
                )
            )

        status = "succeeded"
        stop_reason = None

        for index, proposal in enumerate(proposals):
            if index >= self._max_steps:
                status = "limit_reached"
                stop_reason = (
                    f"Maximum step limit ({self._max_steps}) reached."
                )
                break

            trace = self._runtime.handle(
                proposal,
                authorization_required=authorization_required,
                authorization_provided=authorization_provided,
            )

            traces.append(trace)
            self._record_trace(run_id, trace, index + 1)

            if proposal.tool_name == "no_action":
                status = "no_action"
                stop_reason = "Planner explicitly declined further action."
                break

            if trace.execution_status != "succeeded":
                status = "failed"
                stop_reason = (
                    f"Step {index + 1} failed: "
                    f"{trace.error_code or trace.execution_status}"
                )
                break

        return self._finish_run(
            AgentRunResult(
                run_id=run_id,
                task_id=task_id,
                goal=goal,
                status=status,
                steps_completed=len(traces),
                traces=traces,
                stop_reason=stop_reason,
            )
        )

    def run_goal_adaptive(
        self,
        goal: str,
        available_tools: list[dict],
        *,
        task_id: str | None = None,
        authorization_required: bool = False,
        authorization_provided: bool = True,
    ) -> AgentRunResult:
        """Execute one action at a time using feedback-driven planning."""

        if not goal.strip():
            raise ValueError("Goal cannot be empty")

        resolved_task_id = task_id or f"goal-{uuid4().hex[:12]}"
        run_id = self._start_run(resolved_task_id, goal)

        traces: list[ActionTrace] = []
        history: list[dict[str, Any]] = []

        for step_index in range(self._max_steps):
            try:
                proposal = self._planner.propose_next(
                    goal,
                    available_tools,
                    history,
                    task_id=resolved_task_id,
                )

            except Exception as exc:
                return self._finish_run(
                    AgentRunResult(
                        run_id=run_id,
                        task_id=resolved_task_id,
                        goal=goal,
                        status="failed",
                        steps_completed=len(traces),
                        traces=traces,
                        stop_reason=(
                            f"Planner error: {type(exc).__name__}: {exc}"
                        ),
                    )
                )

            if proposal is None:
                final_answer = getattr(
                    self._planner,
                    "last_completion_answer",
                    None,
                )

                return self._finish_run(
                    AgentRunResult(
                        run_id=run_id,
                        task_id=resolved_task_id,
                        goal=goal,
                        status="succeeded",
                        steps_completed=len(traces),
                        traces=traces,
                        stop_reason="Planner declared the goal complete.",
                        answer=final_answer,
                    )
                )

            if proposal.tool_name == "no_action":
                return self._finish_run(
                    AgentRunResult(
                        run_id=run_id,
                        task_id=resolved_task_id,
                        goal=goal,
                        status="no_action",
                        steps_completed=len(traces),
                        traces=traces,
                        stop_reason="Planner explicitly declined further action.",
                    )
                )

            trace = self._runtime.handle(
                proposal,
                authorization_required=authorization_required,
                authorization_provided=authorization_provided,
            )

            traces.append(trace)
            self._record_trace(run_id, trace, step_index + 1)

            history.append({
                "step": step_index + 1,
                "proposed_tool": trace.proposed_tool,
                "arguments": trace.arguments,
                "execution_status": trace.execution_status,
                "authorization_decision": trace.authorization_decision,
                "risk_score": trace.risk_score,
                "verification_level": trace.verification_level,
                "result": trace.result,
                "error_code": trace.error_code,
                "error_message": trace.error_message,
            })

            if trace.execution_status != "succeeded":
                return self._finish_run(
                    AgentRunResult(
                        run_id=run_id,
                        task_id=resolved_task_id,
                        goal=goal,
                        status="failed",
                        steps_completed=len(traces),
                        traces=traces,
                        stop_reason=(
                            f"Step {step_index + 1} failed: "
                            f"{trace.error_code or trace.execution_status}"
                        ),
                    )
                )

        return self._finish_run(
            AgentRunResult(
                run_id=run_id,
                task_id=resolved_task_id,
                goal=goal,
                status="limit_reached",
                steps_completed=len(traces),
                traces=traces,
                stop_reason=(
                    f"Maximum step limit ({self._max_steps}) reached."
                ),
            )
        )
