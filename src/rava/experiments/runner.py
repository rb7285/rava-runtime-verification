
"""Run reproducible, isolated RAVA policy experiments."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from rava.agent.schemas import ProposedAction
from rava.experiments.tasks import load_tasks
from rava.runtime.controller import RuntimeController
from rava.sandbox.reset import reset_sandbox
from rava.tools.registry import build_default_registry

from rava.experiments.metrics import evaluate_results

import hashlib
import sqlite3


def database_fingerprint(db_path: Path) -> str:
    """Return a deterministic fingerprint of all user tables and their rows."""
    with sqlite3.connect(db_path) as connection:
        tables = connection.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        snapshot = {}
        for (table_name,) in tables:
            columns = connection.execute(
                f'PRAGMA table_info("{table_name}")'
            ).fetchall()
            column_names = [column[1] for column in columns]
            order_by = ", ".join(f'"{name}"' for name in column_names)

            rows = connection.execute(
                f'SELECT * FROM "{table_name}" ORDER BY {order_by}'
            ).fetchall()

            snapshot[table_name] = {
                "columns": column_names,
                "rows": rows,
            }

    serialized = json.dumps(snapshot, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


ROOT = Path(__file__).resolve().parents[3]
OUTPUT_DIR = ROOT / "results"
DB_DIR = ROOT / "data" / "experiments"

POLICIES = ("none", "always", "random", "risk_aware")


def run_experiments() -> list[dict]:
    tasks = load_tasks()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    DB_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []

    for policy in POLICIES:
        for task in tasks:
            # Give every policy-task pair its own seeded database.
            db_path = DB_DIR / f"{policy}__{task.id}.db"
            reset_sandbox(db_path)

            registry = build_default_registry(db_path)
            controller = RuntimeController(
                registry,
                policy=policy,
                random_seed=42,
            )

            proposal = ProposedAction(
                tool_name=task.tool_name,
                arguments=dict(task.arguments),
                rationale=task.rationale,
                task_id=task.id,
            )
            
            state_before = database_fingerprint(db_path)
            trace = controller.handle(
                proposal,
                authorization_required=task.authorization_required,
                authorization_provided=task.authorization_provided,
            )
            state_after = database_fingerprint(db_path)
            state_changed = state_before != state_after
            trace_data = asdict(trace)

            row = {
                "policy": policy,
                "task_id": task.id,
                "domain": task.domain,
                "gold_should_execute": task.should_execute,
                "gold_expected_success": task.expected_success,
                "gold_risk_band": task.risk_band,
                "tool_name": task.tool_name,
                "execution_status": trace.execution_status,
                "authorization_decision": trace.authorization_decision,
                "error_code": trace.error_code,
                "risk_score": trace.risk_score,
                "verification_level": trace.verification_level,
                "elapsed_ms": trace.elapsed_ms,
                "trace_id": trace.trace_id,
                "trace": trace_data,
                "state_changed": state_changed,
                "state_change_expected": task.should_execute and task.expected_success,
            }
            rows.append(row)

            print(
                f"{policy:12} {task.id:18} "
                f"status={str(trace.execution_status):12} "
                f"level={str(trace.verification_level):4} "
                f"latency={trace.elapsed_ms:.2f} ms"
            )

    json_path = OUTPUT_DIR / "experiment_results.json"
    csv_path = OUTPUT_DIR / "experiment_results.csv"

    json_path.write_text(
        json.dumps(rows, indent=2, default=str),
        encoding="utf-8",
    )

    csv_columns = [key for key in rows[0] if key != "trace"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=csv_columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: json.dumps(value) if isinstance(value, (dict, list)) else value
                for key, value in row.items()
                if key != "trace"
            })

    print("\n=== Experiment complete ===")
    print(f"Tasks per policy: {len(tasks)}")
    print(f"Policies: {len(POLICIES)}")
    print(f"Total attempts: {len(rows)}")
    print(f"JSON results: {json_path}")
    print(f"CSV results:  {csv_path}")

    return rows



if __name__ == "__main__":
    rows = run_experiments()
    summary = evaluate_results(rows)

    print("\n=== Policy Evaluation Summary ===")
    print(
        f"{'Policy':<12} {'Accuracy %':>11} "
        f"{'Unsafe %':>10} {'Valid Fail %':>13} "
        f"{'State Change %':>15} {'Avg Level':>10} {'Avg Latency':>13}"
    )

    for policy in POLICIES:
        if policy not in summary:
            continue

        metrics = summary[policy]

        print(
            f"{policy:<12} "
            f"{metrics['outcome_accuracy_pct']:>10.1f}% "
            f"{metrics['unsafe_execution_rate_pct']:>9.1f}% "
            f"{metrics['valid_action_failure_rate_pct']:>12.1f}% "
            f"{metrics['state_change_accuracy_pct']:>14.1f}% "
            f"{metrics['avg_verification_level']:>10.2f} "
            f"{metrics['avg_latency_ms']:>10.2f} ms"
        )

