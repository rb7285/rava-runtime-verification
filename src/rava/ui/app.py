
"""Streamlit interface for the RAVA research prototype."""

from __future__ import annotations

import json
import os
from pathlib import Path
import pandas as pd

import streamlit as st

import plotly.express as px
import plotly.graph_objects as go
from collections import Counter

from rava.agent.llm_runner import run_goal
from rava.agent.run_store import AgentRunStore
from rava.sandbox.reset import reset_sandbox
from rava.sandbox.db import schema_is_initialized

from rava.runtime.audit import get_recent_audit_events


PROJECT_ROOT = Path(__file__).resolve().parents[3]
SANDBOX_DB = PROJECT_ROOT / "data" / "streamlit_agent.db"
RUN_DB = PROJECT_ROOT / "data" / "agent_runs.db"

if not schema_is_initialized(SANDBOX_DB):
    reset_sandbox(SANDBOX_DB)

POLICIES = {
    "Risk-aware": "risk_aware",
    "Always verify": "always",
    "Random verification": "random",
    "No verification": "none",
}

st.set_page_config(
    page_title="RAVA | Research Demo",
    page_icon="🛡️",
    layout="wide",
)

st.title("🛡️ RAVA")
st.subheader("Risk-Aware Selective Verification for LLM Agents")
st.caption(
    "Research prototype: LLM planning → runtime risk assessment → "
    "verification and authorization → sandbox execution."
)

with st.sidebar:
    st.header("Runtime configuration")

    policy_label = st.selectbox(
        "Verification policy",
        options=list(POLICIES.keys()),
        index=0,
    )

    require_authorization = st.checkbox(
        "Require authorization for state-changing actions",
        value=True,
    )

    authorization_provided = st.checkbox(
        "Authorization provided",
        value=False,
        help=(
            "Enable only when you intend to authorize a proposed "
            "state-changing action in the synthetic sandbox."
        ),
    )

    st.divider()
    st.markdown("**Execution environment**")
    st.write("Persistent synthetic ticket/order database")
    st.caption(
        "Changes persist between runs. Reset the database "
        "only when you want to restore the original demo data."
    )

    if st.button("Reset demo database", use_container_width=True):
        reset_sandbox(SANDBOX_DB)
        st.session_state.pop("rava_last_result", None)
        st.session_state.pop("rava_last_goal", None)
        st.session_state.pop("rava_last_policy", None)
        st.success("Demo database reset to its original seed data.")
        st.rerun()

st.markdown("### Give the agent a goal")

with st.form("rava_goal_form"):
    goal = st.text_area(
        "Natural-language goal",
        value="Inspect synthetic ticket 1",
        placeholder=(
            "Example: Change the status of ticket 1 to closed"
        ),
        height=100,
    )

    submitted = st.form_submit_button(
        "Run RAVA agent",
        type="primary",
        use_container_width=True,
    )

if submitted:
    if not goal.strip():
        st.warning("Enter a goal before running the agent.")
    elif not os.getenv("RAVA_LLM_API_KEY"):
        st.error(
            "RAVA_LLM_API_KEY is not available. Check your local "
            ".env configuration. Do not paste your API key here."
        )
    elif require_authorization and not authorization_provided:
        st.info(
            "Authorization is required. The runtime will deny "
            "state-changing actions unless authorization is provided."
        )

    with st.spinner("The LLM is proposing an action and RAVA is evaluating it..."):
        try:
            result = run_goal(
                goal.strip(),
                db_path=SANDBOX_DB,
                policy=POLICIES[policy_label],
                authorization_required=require_authorization,
                authorization_provided=authorization_provided,
                reset_before_run=False,
                run_db_path=RUN_DB,
            )
            st.session_state["rava_last_result"] = result
            st.session_state["rava_last_policy"] = policy_label
            st.session_state["rava_last_goal"] = goal.strip()
        except Exception as exc:
            st.error(f"Run failed: {type(exc).__name__}: {exc}")


result = st.session_state.get("rava_last_result")

if result:
    st.divider()
    st.header("Execution Results")

    traces = result.get("traces", [])

    # Backward compatibility with older single-action results.
    if not traces:
        old_trace = result.get("trace", {})
        if isinstance(old_trace, dict) and old_trace:
            traces = [old_trace]

    status = str(result.get("status", "unknown")).upper()
    steps_completed = result.get("steps_completed", len(traces))
    stop_reason = result.get("stop_reason", "Not recorded")

    risk_scores = [
        trace.get("risk_score")
        for trace in traces
        if isinstance(trace.get("risk_score"), (int, float))
    ]

    total_latency = sum(
        trace.get("elapsed_ms", 0)
        for trace in traces
        if isinstance(trace.get("elapsed_ms"), (int, float))
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Run status", status)
    col2.metric("Steps completed", steps_completed)
    col3.metric(
        "Average risk score",
        f"{sum(risk_scores) / len(risk_scores):.3f}"
        if risk_scores else "N/A",
    )
    col4.metric("Total execution time", f"{total_latency:.2f} ms")

    st.caption(
        f"Run ID: {result.get('run_id', 'Not available')} "
        f"| Policy: {st.session_state.get('rava_last_policy', '')}"
    )

    st.markdown("### Goal")
    st.write(result.get("goal", ""))

    st.markdown("### Completion reason")
    st.info(stop_reason)

    
    # ---------------------------------------------------------
    # User-facing response and operation result
    # ---------------------------------------------------------

    answer = result.get("answer")

    # Case 1: General knowledge or conversational response
    if answer:
        st.markdown("### Agent Response")
        st.success(answer)

    # Case 2: Agent performed one or more tool operations
    successful_traces = [
        trace
        for trace in traces
        if str(trace.get("execution_status", "")).lower() == "succeeded"
    ]

    if successful_traces:
        latest_trace = successful_traces[-1]

        tool_name = latest_trace.get("proposed_tool", "unknown")
        side_effect = latest_trace.get("side_effect", "unknown")
        tool_result = latest_trace.get("result") or {}

        if tool_result.get("ok"):
            current_data = tool_result.get("data")
            previous_data = tool_result.get("previous_data")

            st.markdown("### Operation Result")

            if side_effect == "read_only":
                st.success("Retrieved successfully")
            else:
                st.success("Operation completed successfully")

            st.caption(f"Executed tool: `{tool_name}`")

            # Display a single retrieved or updated record
            if isinstance(current_data, dict):

                record_id = current_data.get("id")

                if record_id is not None:
                    st.subheader(f"Record #{record_id}")

                # Show actual changes using captured before/after values
                if isinstance(previous_data, dict):
                    changes = []

                    for field, old_value in previous_data.items():
                        if field == "items":
                            continue

                        new_value = current_data.get(field)

                        if old_value != new_value:
                            changes.append({
                                "Field": field.replace("_", " ").title(),
                                "Previous value": old_value,
                                "New value": new_value,
                            })

                    if changes:
                        st.markdown("#### Changes made")
                        st.dataframe(
                            changes,
                            use_container_width=True,
                            hide_index=True,
                        )
                    else:
                        st.info("No field-level differences were recorded.")

                # Show the complete current record
                st.markdown("#### Complete record")

                record_rows = [
                    {
                        "Field": field.replace("_", " ").title(),
                        "Value": value,
                    }
                    for field, value in current_data.items()
                    if field != "items"
                ]

                if record_rows:
                    st.dataframe(
                        record_rows,
                        use_container_width=True,
                        hide_index=True,
                    )

                # Display associated cart/order items, if present
                items = current_data.get("items")

                if isinstance(items, list) and items:
                    st.markdown("#### Associated items")
                    st.dataframe(
                        items,
                        use_container_width=True,
                        hide_index=True,
                    )

            # Display list operations
            elif isinstance(current_data, list):
                st.markdown("#### Retrieved records")

                if current_data:
                    st.dataframe(
                        current_data,
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.info("The operation succeeded but returned no records.")

            else:
                st.write(current_data)

            st.caption(
                f"Source: `{tool_name}` · "
                f"{side_effect.replace('_', ' ').title()} operation"
            )

    elif not traces and status == "SUCCEEDED" and not answer:
        st.warning(
            "The agent completed without tool actions, "
            "but no final answer was returned."
        )

    # Display failed tool operations clearly
    failed_traces = [
        trace
        for trace in traces
        if str(trace.get("execution_status", "")).lower() == "failed"
    ]

    if failed_traces and not successful_traces:
        latest_failure = failed_traces[-1]

        st.markdown("### Operation Result")
        st.error("The requested operation could not be completed.")

        if latest_failure.get("error_code"):
            st.write(
                f"**Error:** {latest_failure.get('error_code')}"
            )

        if latest_failure.get("error_message"):
            st.write(latest_failure.get("error_message"))

    st.markdown("### Agent execution timeline")


    if not traces:
        st.info("No tool actions were recorded for this run.")

    for index, trace in enumerate(traces, start=1):
        tool_name = trace.get("proposed_tool", "unknown")
        execution_status = str(
            trace.get("execution_status", "unknown")
        ).lower()

        risk_score = trace.get("risk_score")
        verification_level = trace.get("verification_level")
        authorization = trace.get(
            "authorization_decision", "unknown"
        )

        if execution_status == "succeeded":
            status_icon = "✅"
        elif execution_status in ("denied", "blocked"):
            status_icon = "⛔"
        else:
            status_icon = "⚠️"

        with st.expander(
            f"{status_icon} Step {index}: {tool_name} — "
            f"{execution_status.upper()}",
            expanded=(index == 1),
        ):
            step_col1, step_col2, step_col3, step_col4 = st.columns(4)

            step_col1.metric(
                "Risk score",
                f"{risk_score:.3f}"
                if isinstance(risk_score, (int, float))
                else "N/A",
            )

            step_col2.metric(
                "Verification level",
                str(verification_level)
                if verification_level is not None
                else "N/A",
            )

            step_col3.metric(
                "Authorization",
                str(authorization).replace("_", " ").title(),
            )

            elapsed = trace.get("elapsed_ms")
            step_col4.metric(
                "Latency",
                f"{elapsed:.2f} ms"
                if isinstance(elapsed, (int, float))
                else "N/A",
            )

            st.markdown("**Proposed tool arguments**")
            st.json(trace.get("arguments", {}))

            st.markdown("**Planner rationale**")
            st.write(trace.get("rationale", "Not recorded"))

            st.markdown("**Runtime decision**")
            st.write(
                "**Authorization reason:**",
                trace.get("authorization_reason", "Not recorded"),
            )
            st.write(
                "**Side effect:**",
                trace.get("side_effect", "Not recorded"),
            )

            if trace.get("error_code"):
                st.error(
                    f"{trace.get('error_code')}: "
                    f"{trace.get('error_message') or 'No additional details'}"
                )

            tool_result = trace.get("result")

            if tool_result is not None:
                st.markdown("**Tool execution result**")
                st.json(tool_result)

            with st.popover("View complete technical trace"):
                st.json(trace)

    st.download_button(
        "Download complete run trace",
        data=json.dumps(result, indent=2, default=str),
        file_name=f"rava-run-{result.get('run_id', 'latest')}.json",
        mime="application/json",
    )

st.divider()

# ---------------------------------------------------------
# Persistent Run History
# ---------------------------------------------------------

st.header("🧾 Agent Run History")
st.caption(
    "Previously executed adaptive agent workflows, retrieved "
    "from persistent SQLite storage."
)

if not RUN_DB.exists():
    st.info("No agent runs have been stored yet.")
else:
    try:
        run_store = AgentRunStore(RUN_DB)
        recent_runs = run_store.list_runs(limit=50)

        if not recent_runs:
            st.info("No agent runs have been recorded yet.")
        else:
            history_rows = [
                {
                    "Run ID": run["run_id"][:8],
                    "Goal": run.get("goal"),
                    "Status": run.get("status"),
                    "Steps": run.get("steps_completed"),
                    "Created": run.get("created_at"),
                }
                for run in recent_runs
            ]

            st.dataframe(
                history_rows,
                use_container_width=True,
                hide_index=True,
            )

            run_options = {
                (
                    f"{run.get('created_at')} | "
                    f"{run.get('goal') or 'No goal'} | "
                    f"{run.get('status')} | "
                    f"{run['run_id'][:8]}"
                ): run["run_id"]
                for run in recent_runs
            }

            selected_run_label = st.selectbox(
                "Inspect a previous run",
                options=list(run_options.keys()),
                key="rava_run_history_selection",
            )

            selected_run_id = run_options[selected_run_label]
            selected_run = run_store.get_run(selected_run_id)

            if selected_run:
                st.markdown("### Selected run details")

                history_col1, history_col2, history_col3 = st.columns(3)

                history_col1.metric(
                    "Status",
                    selected_run.get("status", "unknown").upper(),
                )

                history_col2.metric(
                    "Steps completed",
                    selected_run.get("steps_completed", 0),
                )

                history_col3.metric(
                    "Recorded traces",
                    len(selected_run.get("traces", [])),
                )

                st.write("**Goal:**", selected_run.get("goal"))
                st.write(
                    "**Stop reason:**",
                    selected_run.get("stop_reason") or "Not recorded",
                )

                with st.expander("View historical execution traces"):
                    for trace in selected_run.get("traces", []):
                        st.markdown(
                            f"**Step {trace.get('step_number')}: "
                            f"{trace.get('proposed_tool', 'unknown')}**"
                        )
                        st.json(trace)

                st.download_button(
                    "Download selected historical run",
                    data=json.dumps(
                        selected_run,
                        indent=2,
                        default=str,
                    ),
                    file_name=f"rava-run-{selected_run_id}.json",
                    mime="application/json",
                    key=f"download_run_{selected_run_id}",
                )

    except (sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        st.error(
            f"Could not load agent run history: "
            f"{type(exc).__name__}: {exc}"
        )

st.divider()

st.caption(
    "RAVA research prototype — the LLM proposes actions; "
    "the runtime remains responsible for risk assessment, "
    "verification, authorization, and execution."
)



# ---------------------------------------------------------
# Runtime Analytics — Interactive Research Visualizations
# ---------------------------------------------------------

st.divider()
st.header("📈 Runtime Analytics")
st.caption(
    "Interactive analysis of risk assessment, verification, "
    "authorization, and execution behavior."
)

if RUN_DB.exists():
    try:
        analytics_store = AgentRunStore(RUN_DB)
        analytics_runs = analytics_store.list_runs(limit=500)

        action_rows = []

        for run in analytics_runs:
            full_run = analytics_store.get_run(run["run_id"])

            if not full_run:
                continue

            for trace in full_run.get("traces", []):
                risk = trace.get("risk_score")
                latency = trace.get("elapsed_ms")
                verification = trace.get("verification_level")

                risk = (
                    float(risk)
                    if isinstance(risk, (int, float))
                    else None
                )

                latency = (
                    float(latency)
                    if isinstance(latency, (int, float))
                    else None
                )

                verification = (
                    int(verification)
                    if isinstance(verification, (int, float))
                    else None
                )

                if risk is None:
                    risk_band = "Unknown"
                elif risk <= 0.2:
                    risk_band = "Very Low"
                elif risk <= 0.4:
                    risk_band = "Low"
                elif risk <= 0.6:
                    risk_band = "Moderate"
                elif risk <= 0.8:
                    risk_band = "High"
                else:
                    risk_band = "Very High"

                goal = run.get("goal") or "No goal"

                action_rows.append({
                    "run_id": run["run_id"],
                    "run_label": (
                        f"{goal[:35]} "
                        f"({run['run_id'][:8]})"
                    ),
                    "created_at": run.get("created_at"),
                    "step": trace.get("step_number", 1),
                    "tool": trace.get(
                        "proposed_tool",
                        trace.get("tool_name", "unknown"),
                    ),
                    "risk": risk,
                    "risk_band": risk_band,
                    "verification": (
                        str(verification)
                        if verification is not None
                        else "Unknown"
                    ),
                    "verification_numeric": verification,
                    "authorization": str(
                        trace.get(
                            "authorization_decision",
                            "unknown",
                        )
                    ).lower(),
                    "outcome": str(
                        trace.get("execution_status", "unknown")
                    ).lower(),
                    "side_effect": str(
                        trace.get("side_effect", "unknown")
                    ).lower(),
                    "latency": latency,
                })

        if not action_rows:
            st.info("No execution traces are available yet.")

        else:
            df = pd.DataFrame(action_rows)

            # Summary metrics
            c1, c2, c3, c4 = st.columns(4)

            c1.metric("Recorded actions", len(df))
            c2.metric("Agent runs", df["run_id"].nunique())

            c3.metric(
                "Mean risk score",
                f"{df['risk'].mean():.3f}"
                if df["risk"].notna().any()
                else "N/A",
            )

            c4.metric(
                "Mean latency",
                f"{df['latency'].mean():.2f} ms"
                if df["latency"].notna().any()
                else "N/A",
            )

            st.divider()

            with st.expander("Inspect underlying analytics records"):
                st.dataframe(
                    df,
                    use_container_width=True,
                    hide_index=True,
                )

    except (sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        st.error(
            f"Could not generate runtime analytics: "
            f"{type(exc).__name__}: {exc}"
        )

else:
    st.info("The agent run database has not been created yet.")


# ---------------------------------------------------------
# Database Explorer
# ---------------------------------------------------------
import sqlite3


st.divider()
st.header("🗄️ Database Explorer")
st.caption(
    "Explore the actual synthetic SQLite database used by RAVA. "
    "This section is read-only."
)


def quote_sqlite_identifier(identifier: str) -> str:
    """Safely quote a SQLite table or column identifier."""
    return '"' + identifier.replace('"', '""') + '"'


try:
    with sqlite3.connect(SANDBOX_DB) as connection:
        connection.row_factory = sqlite3.Row

        # Discover the tables that actually exist in this database.
        table_rows = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        table_names = [row["name"] for row in table_rows]

        if not table_names:
            st.info("No tables were found in the demo database.")
        else:
            st.success(f"Found {len(table_names)} database tables.")

            selected_table = st.selectbox(
                "Choose a table to inspect",
                options=table_names,
                key="rava_explorer_table",
            )

            # Display the selected table's schema.
            quoted_table = quote_sqlite_identifier(selected_table)

            columns = connection.execute(
                f"PRAGMA table_info({quoted_table})"
            ).fetchall()

            st.subheader(f"Table: {selected_table}")

            schema_data = [
                {
                    "Column": column["name"],
                    "Data type": column["type"] or "Not specified",
                    "Primary key": "Yes" if column["pk"] else "No",
                    "Required": "Yes" if column["notnull"] else "No",
                }
                for column in columns
            ]

            st.markdown("**Column definitions**")
            st.dataframe(
                schema_data,
                use_container_width=True,
                hide_index=True,
            )

            # Count all rows, then show up to 100.
            total_rows = connection.execute(
                f"SELECT COUNT(*) FROM {quoted_table}"
            ).fetchone()[0]

            st.metric("Total rows in this table", total_rows)

            records = connection.execute(
                f"SELECT * FROM {quoted_table} LIMIT 100"
            ).fetchall()

            st.markdown("**Stored records (maximum 100 displayed)**")

            record_data = [dict(record) for record in records]

            if record_data:
                st.dataframe(
                    record_data,
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("This table currently has no records.")

except sqlite3.Error as exc:
    st.error(f"Could not inspect the database: {exc}")



# ---------------------------------------------------------
# Persistent Audit History
# ---------------------------------------------------------
st.divider()
st.header("📜 Audit History")
st.caption(
    "Review recorded agent actions, runtime decisions, "
    "verification levels, and execution outcomes."
)

try:
    audit_events = get_recent_audit_events(SANDBOX_DB, limit=1000)

    if not audit_events:
        st.info(
            "No audit records yet. Run an agent request above "
            "to create the first record."
        )
    else:
        # Summary metrics across the records currently loaded.
        total_events = len(audit_events)

        successful_events = sum(
            event["execution_status"] == "succeeded"
            for event in audit_events
        )

        denied_events = sum(
            event["authorization_decision"] == "denied"
            for event in audit_events
        )

        col1, col2, col3 = st.columns(3)
        col1.metric("Recorded actions", total_events)
        col2.metric("Successful executions", successful_events)
        col3.metric("Authorization denials", denied_events)

        st.markdown("### Filter records")

        filter_col1, filter_col2 = st.columns(2)

        policies = sorted({
            event["policy"] for event in audit_events
        })

        statuses = sorted({
            event["execution_status"] for event in audit_events
        })

        with filter_col1:
            selected_policy = st.selectbox(
                "Verification policy",
                options=["All"] + policies,
                key="audit_policy_filter",
            )

        with filter_col2:
            selected_status = st.selectbox(
                "Execution status",
                options=["All"] + statuses,
                key="audit_status_filter",
            )

        filtered_events = [
            event for event in audit_events
            if (
                selected_policy == "All"
                or event["policy"] == selected_policy
            )
            and (
                selected_status == "All"
                or event["execution_status"] == selected_status
            )
        ]

        st.markdown(
            f"**Showing {len(filtered_events)} of "
            f"{total_events} recorded actions**"
        )

        # Keep the table compact and readable.
        display_columns = [
            "recorded_at",
            "goal",
            "policy",
            "proposed_tool",
            "risk_score",
            "verification_level",
            "authorization_decision",
            "execution_status",
            "error_code",
        ]

        display_rows = [
            {
                column: event.get(column)
                for column in display_columns
            }
            for event in filtered_events
        ]

        if display_rows:
            st.dataframe(
                display_rows,
                use_container_width=True,
                hide_index=True,
            )

            # Inspect one complete event and its original trace.
            event_options = {
                (
                    f'{event["recorded_at"]} | '
                    f'{event["proposed_tool"] or "unknown tool"} | '
                    f'{event["execution_status"]} | '
                    f'{event["trace_id"]}'
                ): event
                for event in filtered_events
            }

            selected_event_label = st.selectbox(
                "Inspect a complete audit event",
                options=list(event_options.keys()),
                key="audit_event_detail",
            )

            selected_event = event_options[selected_event_label]

            with st.expander("View raw audit data"):
                st.json(json.loads(selected_event["trace_json"]))

            st.download_button(
                "Download selected trace as JSON",
                data=selected_event["trace_json"],
                file_name=f'rava-trace-{selected_event["trace_id"]}.json',
                mime="application/json",
            )
        else:
            st.info("No audit records match these filters.")

except (sqlite3.Error, ValueError, KeyError, TypeError) as exc:
    st.error(
        f"Could not display audit history: "
        f"{type(exc).__name__}: {exc}"
    )



# ---------------------------------------------------------
# Experiment Dashboard
# ---------------------------------------------------------

from rava.experiments.metrics import evaluate_results

st.divider()
st.header("📊 Experiment Dashboard")
st.caption("Compare verification policies using the saved experiment results.")

RESULTS_FILE = PROJECT_ROOT / "results" / "experiment_results.json"

if not RESULTS_FILE.exists():
    st.info("No experiment results found. Run: python -m rava.experiments.runner")
else:
    try:
        with open(RESULTS_FILE, "r", encoding="utf-8") as file:
            experiment_data = json.load(file)

        experiment_rows = (
            experiment_data.get("results", [])
            if isinstance(experiment_data, dict)
            else experiment_data
        )

        if not experiment_rows:
            st.warning("The experiment results file is empty.")
        else:
            summary = evaluate_results(experiment_rows)

            summary_rows = []
            for policy, metrics in summary.items():
                summary_rows.append({
                    "Policy": policy,
                    "Avg verification level": round(
                        metrics["avg_verification_level"], 2
                    ),
                    "Avg latency (ms)": round(
                        metrics["avg_latency_ms"], 2
                    ),
                })

            st.metric("Total experiment attempts", len(experiment_rows))
            st.dataframe(summary_rows, use_container_width=True, hide_index=True)


            st.subheader("Verification cost")
            cost_data = {
                row["Policy"]: {
                    "Average verification level": row["Avg verification level"],
                    "Average latency (ms)": row["Avg latency (ms)"],
                }
                for row in summary_rows
            }
            cost_col1, cost_col2 = st.columns(2)
            with cost_col1:
                st.caption("Average verification level")
                st.bar_chart({
                    row["Policy"]: row["Avg verification level"]
                    for row in summary_rows
                })
            with cost_col2:
                st.caption("Average latency (ms)")
                st.bar_chart({
                    row["Policy"]: row["Avg latency (ms)"]
                    for row in summary_rows
                })

            st.subheader("Individual experiment attempts")
            st.dataframe(
                experiment_rows,
                use_container_width=True,
                hide_index=True,
            )

            st.download_button(
                "Download experiment results (CSV)",
                data=__import__("csv").DictWriter
                if False else __import__("pandas").DataFrame(
                    experiment_rows
                ).to_csv(index=False),
                file_name="rava_experiment_results.csv",
                mime="text/csv",
            )

    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
        st.error(f"Could not load experiment results: {exc}")
