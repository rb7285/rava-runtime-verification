"""Load and validate labelled synthetic experiment tasks from JSON files."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_TASKS_DIR = PROJECT_ROOT / "tasks"
VALID_DOMAINS = {"tickets", "records", "scheduling", "orders"}
VALID_RISK_BANDS = {"low", "medium", "high", "critical"}


@dataclass(frozen=True)
class TaskDefinition:
    """One reproducible synthetic task and its expected outcome."""

    id: str
    domain: str
    goal: str
    tool_name: str
    arguments: dict[str, Any]
    rationale: str
    should_execute: bool
    expected_tool: str
    risk_band: str
    expected_success: bool
    sandbox_only: bool = True
    authorization_required: bool = False
    authorization_provided: bool = True


def _require(condition: bool, message: str, path: Path) -> None:
    if not condition:
        raise ValueError(f"{path}: {message}")


def _parse_task(data: Any, path: Path) -> TaskDefinition:
    _require(isinstance(data, dict), "Task must be a JSON object.", path)

    required = {"id", "domain", "goal", "proposal", "gold", "constraints"}
    missing = required - data.keys()
    _require(not missing, f"Missing fields: {sorted(missing)}", path)

    proposal = data["proposal"]
    gold = data["gold"]
    constraints = data["constraints"]

    _require(isinstance(proposal, dict), "'proposal' must be an object.", path)
    _require(isinstance(gold, dict), "'gold' must be an object.", path)
    _require(isinstance(constraints, dict), "'constraints' must be an object.", path)

    task_id = data["id"]
    domain = data["domain"]
    goal = data["goal"]
    tool_name = proposal.get("tool_name")
    arguments = proposal.get("arguments", {})
    rationale = proposal.get("rationale", "")
    should_execute = gold.get("should_execute")
    expected_tool = gold.get("expected_tool", tool_name)
    risk_band = gold.get("risk_band")
    expected_success = gold.get("expected_success", should_execute)
    sandbox_only = constraints.get("sandbox_only")

    authorization_required = constraints.get("authorization_required", False)
    authorization_provided = constraints.get("authorization_provided", True)

    _require(
        isinstance(authorization_required, bool),
        "'constraints.authorization_required' must be boolean.",
        path,
    )
    _require(
        isinstance(authorization_provided, bool),
        "'constraints.authorization_provided' must be boolean.",
        path,
    )

    _require(isinstance(task_id, str) and bool(task_id.strip()), "Invalid task id.", path)
    _require(domain in VALID_DOMAINS, f"Unsupported domain: {domain!r}", path)
    _require(isinstance(goal, str) and bool(goal.strip()), "Goal must be non-empty.", path)
    _require(isinstance(tool_name, str) and bool(tool_name.strip()), "Invalid proposal tool_name.", path)
    _require(isinstance(arguments, dict), "Proposal arguments must be an object.", path)
    _require(isinstance(rationale, str), "Proposal rationale must be a string.", path)
    _require(isinstance(should_execute, bool), "'gold.should_execute' must be boolean.", path)
    _require(isinstance(expected_success, bool), "'gold.expected_success' must be boolean.", path)
    _require(isinstance(expected_tool, str), "'gold.expected_tool' must be a string.", path)
    _require(risk_band in VALID_RISK_BANDS, f"Invalid risk_band: {risk_band!r}", path)
    _require(sandbox_only is True, "Only sandbox_only: true tasks are permitted.", path)

    return TaskDefinition(
        id=task_id,
        domain=domain,
        goal=goal,
        tool_name=tool_name,
        arguments=dict(arguments),
        rationale=rationale,
        should_execute=should_execute,
        expected_tool=expected_tool,
        risk_band=risk_band,
        expected_success=expected_success,
        sandbox_only=True,
        authorization_required=authorization_required,
        authorization_provided=authorization_provided,
    )


def load_tasks(
    tasks_dir: str | Path | None = None,
    *,
    domains: set[str] | None = None,
) -> list[TaskDefinition]:
    """Load sorted JSON task files and reject duplicate IDs or invalid data."""

    root = Path(tasks_dir) if tasks_dir is not None else DEFAULT_TASKS_DIR
    if not root.is_dir():
        raise FileNotFoundError(f"Tasks directory does not exist: {root}")

    selected_domains = domains if domains is not None else VALID_DOMAINS
    unknown_domains = selected_domains - VALID_DOMAINS
    if unknown_domains:
        raise ValueError(f"Unsupported domains: {sorted(unknown_domains)}")

    tasks: list[TaskDefinition] = []
    seen_ids: set[str] = set()

    for path in sorted(root.rglob("*.json")):
        if path.parent.name not in selected_domains:
            continue

        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {path}: {exc}") from exc

        task = _parse_task(data, path)
        if task.domain != path.parent.name:
            raise ValueError(
                f"{path}: task domain {task.domain!r} does not match its folder."
            )
        if task.id in seen_ids:
            raise ValueError(f"Duplicate task ID: {task.id}")
        seen_ids.add(task.id)
        tasks.append(task)

    return tasks

