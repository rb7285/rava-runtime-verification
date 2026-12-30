"""OpenAI-compatible LLM planner. Proposes actions only; never executes tools."""

from __future__ import annotations

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv

from rava.agent.schemas import ProposedAction


def build_planner_prompt(goal: str, available_tools: list[dict]) -> str:
    """Build a constrained prompt for generating one tool proposal."""
    tools_json = json.dumps(available_tools, indent=2)
    return f"""
You are the planning component of RAVA, a research framework for safe
tool-using LLM agents.

Your only job is to propose one tool action for the user's goal.
You MUST NOT claim that an action has been executed.
You MUST NOT decide that an action is authorized.
Choose only a tool listed in the available-tools list.
Use arguments matching the tool's documented schema.

IMPORTANT RULES:
1. If the user asks a general knowledge question that does not require
   a tool, choose "no_action" with empty arguments.
2. For such questions, put the actual answer in "rationale".
   Do not explain that tools are unavailable instead of answering.
3. For example, if the user asks "capital of India", return a
   no_action proposal with empty arguments and set rationale to:
   "The capital of India is New Delhi."
4. If the request is unclear, use "no_action" and ask a brief
   clarification question in "rationale".
5. For requests that require an available tool, choose the appropriate
   listed tool and provide arguments matching its schema.
6. Never execute a tool or claim that a proposed action has executed.

User goal:
{goal}

Available tools:
{tools_json}

Return exactly one valid JSON object, with no Markdown fences, using:
{{
  "tool_name": "tool name",
  "arguments": {{}},
  "rationale": "brief explanation"
}}
""".strip()


class OpenAICompatiblePlanner:
    """Call an OpenAI-compatible chat-completions endpoint for proposals."""

    def __init__(
        self,
        *,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        load_dotenv()
        self.model = model or os.getenv("RAVA_LLM_MODEL", "")
        self.base_url = (
            base_url or os.getenv(
                "RAVA_LLM_BASE_URL",
                "https://api.openai.com/v1",
            )
        ).rstrip("/")
        self.api_key = api_key or os.getenv("RAVA_LLM_API_KEY", "")
        self.timeout = timeout
        self.last_completion_answer: str | None = None

        if not self.model:
            raise ValueError("Set RAVA_LLM_MODEL in your .env file.")
        if not self.api_key:
            raise ValueError("Set RAVA_LLM_API_KEY in your .env file.")

    def propose_goal(
        self,
        goal: str,
        available_tools: list[dict],
        *,
        task_id: str = "llm-goal",
    ) -> list[ProposedAction]:
        """Return one typed proposal; this method never executes the action."""
        if not goal.strip():
            raise ValueError("The goal must not be empty.")
        self.last_completion_answer = None

        prompt = build_planner_prompt(goal, available_tools)
        payload = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Return only a JSON object. You propose actions; "
                        "you never execute or authorize them."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "response_format": {"type": "json_object"},
        }
        request = Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "RAVA-Research-Agent/1.0",
            },
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(
                f"LLM API returned HTTP {exc.code}: {detail}"
            ) from exc
        except URLError as exc:
            raise RuntimeError(f"Could not reach LLM API: {exc.reason}") from exc

        try:
            content = result["choices"][0]["message"]["content"]
            action = json.loads(content)
            tool_name = action["tool_name"]
            arguments = action["arguments"]
            rationale = action["rationale"]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("LLM response did not match the expected JSON format.") from exc

        if not isinstance(tool_name, str) or not isinstance(arguments, dict):
            raise ValueError("LLM tool_name must be text and arguments must be an object.")
        if not isinstance(rationale, str):
            raise ValueError("LLM rationale must be text.")

        return [
            ProposedAction(
                tool_name=tool_name,
                arguments=arguments,
                rationale=rationale,
                task_id=task_id,
            )
        ]

    
    def propose_next(
        self,
        goal: str,
        available_tools: list[dict],
        history: list[dict],
        *,
        task_id: str,
    ) -> ProposedAction | None:
        """Propose the next action using previous execution results."""

        if not goal.strip():
            raise ValueError("The goal must not be empty.")

        compact_tools = [
            {
                "name": tool.get("name"),
                "description": tool.get("description"),
                "side_effect": tool.get("side_effect"),
                "parameters": tool.get("parameters"),
                "required": tool.get("required"),
            }
            for tool in available_tools
            if isinstance(tool, dict)
        ]

        compact_history = [
            {
                "step": item.get("step"),
                "proposed_tool": item.get("proposed_tool"),
                "arguments": item.get("arguments"),
                "execution_status": item.get("execution_status"),
                "authorization_decision": item.get("authorization_decision"),
                "risk_score": item.get("risk_score"),
                "verification_level": item.get("verification_level"),
                "result": item.get("result", {}).get("data")
                if isinstance(item.get("result"), dict)
                else None,
                "error_code": item.get("error_code"),
            }
            for item in history
        ]

        prompt = f"""
You are the planning component of RAVA.

Your task is to decide the next action for the user's goal.

You receive:
- The original goal.
- Available tools and their descriptions.
- The execution history of previous actions.

IMPORTANT RULES:
1. Propose exactly one next action, or declare the goal complete.
2. Use only tools from the available-tools list.
3. Never claim that an action has been executed unless its execution
   history explicitly confirms success.
4. Consider previous execution results before proposing another action.
5. Never blindly repeat a failed or denied action.
6. Do not attempt to bypass authorization or runtime verification.
7. If the goal is complete, return done=true.
8. If the goal cannot safely proceed, return done=true and explain why.
9. Do not invent tool results or state.
10. Stop as soon as the user's stated goal has been satisfied.
11. Do not retrieve related entities or additional information unless
    necessary to fulfil the original goal.
12. For a simple inspection request, one successful read operation
    is normally sufficient.
13. Do not perform additional actions merely to provide extra context.
14. For general knowledge questions that do not require tools, answer
    directly using your knowledge and return done=true.
15. For general knowledge questions, put the actual answer in the
    "answer" field. Do not return an empty answer.
16. When a tool-based goal is completed, provide a concise user-facing
    answer based only on confirmed execution history.
17. If the request is unclear, use done=true and put a concise
    clarification question in the answer field.

Original goal:
{goal}

Available tools:
{json.dumps(compact_tools, separators=(",", ":"))}

Execution history:
{json.dumps(compact_history, separators=(",", ":"))}

Return exactly one JSON object.

For completion:
{{
    "done": true,
    "answer": "The actual answer or a concise summary of the completed task.",
    "rationale": "Brief explanation of why the goal is complete."
}}

For another action:
{{
    "done": false,
    "tool_name": "available tool name",
    "arguments": {{}},
    "rationale": "Why this action is the next appropriate step."
}}
""".strip()

        payload = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a proposal-only planner. "
                        "You never execute tools or authorize actions."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "response_format": {"type": "json_object"},
        }

        request = Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "RAVA-Research-Agent/1.0",
            },
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))

            content = result["choices"][0]["message"]["content"]
            action = json.loads(content)

        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(
                f"LLM API returned HTTP {exc.code}: {detail}"
            ) from exc
        except URLError as exc:
            raise RuntimeError(
                f"Could not reach LLM API: {exc.reason}"
            ) from exc
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError(
                "LLM response did not match the expected JSON format."
            ) from exc

        if not isinstance(action, dict):
            raise ValueError("LLM response must be a JSON object.")

        done = action.get("done")

        if not isinstance(done, bool):
            raise ValueError("'done' must be a boolean.")

        if done:
            answer = action.get("answer")

            if not isinstance(answer, str) or not answer.strip():
                answer = action.get("rationale")

            if not isinstance(answer, str) or not answer.strip():
                raise ValueError(
                    "A non-empty answer is required when the planner declares completion."
                )

            self.last_completion_answer = answer.strip()
            return None

        tool_name = action.get("tool_name")
        arguments = action.get("arguments")
        rationale = action.get("rationale")

        if not isinstance(tool_name, str) or not tool_name.strip():
            raise ValueError("A valid tool_name is required.")

        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be a JSON object.")

        if not isinstance(rationale, str):
            raise ValueError("A rationale is required.")

        allowed_tools = {
            tool.get("name")
            for tool in available_tools
            if isinstance(tool, dict)
        }

        if tool_name not in allowed_tools:
            raise ValueError(
                f"Planner selected an unavailable tool: {tool_name}"
            )

        return ProposedAction(
            tool_name=tool_name,
            arguments=arguments,
            rationale=rationale,
            task_id=task_id,
        )

