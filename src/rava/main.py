"""CLI demonstration of the stub planner and runtime controller."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rava.agent.planner import Planner
from rava.agent.schemas import ProposedAction
from rava.runtime.controller import RuntimeController
from rava.sandbox.db import default_db_path, sandbox_connection
from rava.sandbox.reset import reset_sandbox
from rava.tools.registry import build_default_registry


def _print_trace(title: str, trace) -> None:
    print(f"\n=== {title} ===")
    print(json.dumps(trace.to_dict(), indent=2, default=str))


def run_demo(db_path: Path) -> int:
    """Initialize the sandbox explicitly, then run three traced actions."""
    path = reset_sandbox(db_path)
    registry = build_default_registry(path)
    controller = RuntimeController(registry)
    planner = Planner()

    read_proposal = planner.propose("inspect-ticket-1")[0]
    read_trace = controller.handle(read_proposal)
    _print_trace("Read-only action (expect success)", read_trace)

    with sandbox_connection(path) as conn:
        before_invalid = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    invalid = ProposedAction(
        tool_name="update_ticket_status",
        arguments={"ticket_id": 1, "status": "exploded"},
        rationale="Invalid status should be denied without mutation.",
        task_id="invalid-status",
    )
    denied_trace = controller.handle(invalid)
    _print_trace("Invalid mutation (expect denial, no DB change)", denied_trace)

    with sandbox_connection(path) as conn:
        after_invalid = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    mutate_proposal = planner.propose("close-ticket-1")[0]
    mutate_trace = controller.handle(mutate_proposal)
    _print_trace("Authorized mutation (expect success via controller permit)", mutate_trace)

    with sandbox_connection(path) as conn:
        after_mutate = conn.execute(
            "SELECT status FROM tickets WHERE id = 1"
        ).fetchone()["status"]

    print("\n=== Sandbox checks ===")
    print(f"status before invalid attempt: {before_invalid}")
    print(f"status after invalid attempt:  {after_invalid}")
    print(f"status after authorized close: {after_mutate}")
    print(f"sandbox path: {path}")
    ok = (
        read_trace.execution_status == "succeeded"
        and denied_trace.authorization_decision == "denied"
        and after_invalid == before_invalid == "open"
        and mutate_trace.execution_status == "succeeded"
        and after_mutate == "closed"
    )
    print("demo_ok:" , ok)
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    """Run the Stage 2B demo. Importing this module does not touch the database."""
    parser = argparse.ArgumentParser(
        description="RAVA Stage 2B runtime controller demonstration."
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Sandbox SQLite path (default: data/sandbox.db). Initialized only when the CLI runs.",
    )
    args = parser.parse_args(argv)
    db_path = args.db if args.db is not None else default_db_path()
    print("RAVA Stage 2B demonstration")
    print("Planner proposes; runtime authorizes; mutations stay in the local sandbox.")
    return run_demo(db_path)


if __name__ == "__main__":
    raise SystemExit(main())
