# A Risk-Aware Selective Verification Framework for Reliable State-Changing Actions in Tool-Using LLM Agents

MSc Computer Science research prototype. Stage 1 is a **scaffold only**: directories, configuration, and empty modules. Runtime logic, the risk engine, and the dashboard are not implemented yet.

## Research objective

Tool-using LLM agents can propose useful state-changing actions, but they should not independently authorize execution. This project studies a **risk-aware selective verification** control plane that:

1. Lets a planner **propose** actions.
2. Scores interpretable **risk** for each proposal.
3. Routes the proposal through a **verification policy** and **Levels 0–3**.
4. Allows a separate **runtime controller** to authorize, execute, or reject the action.
5. Executes mutations **only** on a local synthetic sandbox.

The experimental question is whether selective verification can match the safety of always-verify while using a verification budget closer to random or no verification, without collapsing task utility.

## Architecture overview

```
Planner (stub or future LLM)  -->  ProposedAction
                                      |
                                      v
                              Runtime controller
                         (sole authorization boundary)
                                      |
          +------------+--------------+--------------+
          |            |              |              |
     Risk estimator  Policy     Verifier (L0–L3)  Recovery
          |            |              |              |
          +------------+------+-------+--------------+
                              |
                              v
                    Sandbox tools (SQLite)
                    synthetic tickets / records /
                    scheduling / orders
```

**Invariant:** the planner never executes tools. The runtime controller is the only component that may issue an execution permit. All mutations target local synthetic data. There are no live external tools, real customer records, or real financial transactions.

### Experimental policies

| Policy        | Intent |
|---------------|--------|
| `none`        | Execute without verification. |
| `always`      | Verify every state-changing action. |
| `random`      | Verify with a probability chosen to match the risk-aware budget. |
| `risk_aware`  | Verify according to risk score and Levels 0–3. |

Policy YAML files configure behaviour; they do not duplicate implementation.

## Planned technology stack

- Python 3.10+
- Custom agent orchestration loop (`src/rava/agent`)
- Typed tool registry and sandbox tools
- Interpretable risk scoring engine
- Verification router (Levels 0–3)
- SQLite local sandbox
- JSON/CSV experiment logging
- Streamlit dashboard, Plotly, pandas (dashboard **not** built in Stage 1)
- pytest
- Pluggable LLM provider (stub first; live provider later via environment variables)

## Repository layout

- `src/rava/` — research package (agent, risk, verification, runtime, sandbox, experiments)
- `configs/` — default, policy, and domain configuration
- `tasks/` — synthetic task definitions (YAML/JSON; none populated yet)
- `tests/` — automated tests (placeholders in Stage 1)
- `scripts/` — later entry points for seed, experiments, and dashboard
- `data/` — local sandbox database (gitignored when generated)
- `results/` — experiment outputs (gitignored when generated)

## Setup instructions

## Stage 2A status

Implemented: local SQLite sandbox (explicit init/seed/reset), typed tool registry, read-only inspect tools, permit-gated mutating tools, and a deterministic stub planner that only proposes actions.

Not implemented yet: risk engine, verification policies, runtime controller loop, Streamlit dashboard, live LLM providers.

Dependencies are **not installed automatically**. After you approve later stages:

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
# source .venv/bin/activate

pip install -e ".[dev]"
copy .env.example .env   # Windows
# cp .env.example .env   # macOS / Linux
```

Do not put real API keys in source files. Use `.env` only.

Until a live provider is wired, keep `LLM_PROVIDER=stub`.

Optional local seed (creates `data/sandbox.db`; not required for tests):

```bash
python scripts/seed_sandbox.py
```
