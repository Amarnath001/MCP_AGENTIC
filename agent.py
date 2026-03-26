"""
Agent loop: receives user input, calls MCP tools (extract_tasks → prioritize_tasks → build_plan),
and returns structured output + explanation.
Uses MCP tool calling when the mcp package is available; otherwise falls back to in-process pipeline.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

# Project root for server spawn
ROOT = Path(__file__).resolve().parent


def _run_pipeline_direct(user_input: str) -> dict:
    """Run the task-planning pipeline without MCP (direct function calls). Used when mcp is not installed."""
    from server import _build_plan_impl, _extract_tasks_impl, _prioritize_tasks_impl

    extract_result = _extract_tasks_impl(user_input)
    tasks = [t.model_dump() for t in extract_result.tasks]
    if not tasks:
        return {
            "extracted_tasks": [],
            "prioritized_tasks": [],
            "plan": {"steps": [], "explanation": extract_result.explanation},
            "explanation": extract_result.explanation,
        }
    prio_result = _prioritize_tasks_impl(tasks)
    ordered = [t.model_dump() for t in prio_result.tasks]
    plan_result = _build_plan_impl(ordered)
    steps = [s.model_dump() for s in plan_result.steps]
    explanation_parts = [
        extract_result.explanation,
        prio_result.explanation,
        plan_result.explanation,
    ]
    return {
        "extracted_tasks": tasks,
        "prioritized_tasks": ordered,
        "plan": {"steps": steps, "explanation": plan_result.explanation},
        "explanation": " | ".join(explanation_parts),
    }


def _parse_tool_result(result: object) -> tuple[dict | list, str]:
    """Parse MCP CallToolResult: prefer structuredContent, else content[].text as JSON."""
    explanation = ""
    data: dict | list = {}
    # Handle both v1 and v2 result shapes
    if hasattr(result, "structuredContent") and result.structuredContent is not None:
        data = result.structuredContent
    if hasattr(result, "content") and result.content:
        for part in result.content:
            if getattr(part, "type", None) == "text" and hasattr(part, "text"):
                try:
                    data = json.loads(part.text)
                except json.JSONDecodeError:
                    explanation = part.text
                break
    if hasattr(result, "explanation"):
        explanation = getattr(result, "explanation", "") or explanation
    if isinstance(data, dict) and "explanation" in data and not explanation:
        explanation = str(data.get("explanation", ""))
    return data, explanation


async def _run_pipeline_mcp(user_input: str) -> dict:
    """Run the pipeline via MCP tool calls (extract_tasks → prioritize_tasks → build_plan)."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "server.py")],
        env=os.environ.copy(),
        cwd=str(ROOT),
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # 1. Extract tasks
            extract_result = await session.call_tool("extract_tasks", {"text": user_input})
            if getattr(extract_result, "isError", False) and extract_result.isError:
                raise RuntimeError(f"extract_tasks failed: {extract_result}")
            data, ext_expl = _parse_tool_result(extract_result)
            if isinstance(data, dict) and "tasks" in data:
                tasks = data["tasks"]
                ext_expl = data.get("explanation", ext_expl)
            else:
                tasks = data if isinstance(data, list) else []

            if not tasks:
                return {
                    "extracted_tasks": [],
                    "prioritized_tasks": [],
                    "plan": {"steps": [], "explanation": ext_expl},
                    "explanation": ext_expl,
                }

            # 2. Prioritize
            prio_result = await session.call_tool("prioritize_tasks", {"tasks": tasks})
            if getattr(prio_result, "isError", False) and prio_result.isError:
                raise RuntimeError(f"prioritize_tasks failed: {prio_result}")
            data, prio_expl = _parse_tool_result(prio_result)
            if isinstance(data, dict) and "tasks" in data:
                ordered = data["tasks"]
                prio_expl = data.get("explanation", prio_expl)
            else:
                ordered = tasks

            # 3. Build plan
            plan_result = await session.call_tool("build_plan", {"tasks": ordered})
            if getattr(plan_result, "isError", False) and plan_result.isError:
                raise RuntimeError(f"build_plan failed: {plan_result}")
            data, plan_expl = _parse_tool_result(plan_result)
            if isinstance(data, dict) and "steps" in data:
                steps = data["steps"]
                plan_expl = data.get("explanation", plan_expl)
            else:
                steps = [{"step_number": i, "description": t.get("title", "")} for i, t in enumerate(ordered, 1)]

            return {
                "extracted_tasks": tasks,
                "prioritized_tasks": ordered,
                "plan": {"steps": steps, "explanation": plan_expl},
                "explanation": f"{ext_expl} | {prio_expl} | {plan_expl}",
            }


def run_agent(user_input: str) -> dict:
    """Run the agent pipeline (MCP or direct) and return the combined result."""
    try:
        from mcp import ClientSession  # noqa: F401
        use_mcp = True
    except ImportError:
        use_mcp = False

    if use_mcp:
        try:
            return asyncio.run(_run_pipeline_mcp(user_input))
        except Exception as e:
            # Fallback to direct if MCP server fails (e.g. missing deps)
            return _run_pipeline_direct(user_input)
    return _run_pipeline_direct(user_input)


def print_output(result: dict) -> None:
    """Print structured output and explanation to stdout."""
    print("\n=== EXTRACTED TASKS ===\n")
    for i, t in enumerate(result.get("extracted_tasks", []), 1):
        title = t.get("title", "")
        cat = t.get("category", "")
        urg = t.get("urgency", "")
        est = t.get("estimated_minutes", "")
        print(f"  {i}. {title}  [category={cat}, urgency={urg}, est_min={est}]")
    print("\n=== PRIORITIZED ORDER ===\n")
    for i, t in enumerate(result.get("prioritized_tasks", []), 1):
        print(f"  {i}. {t.get('title', '')}")
    print("\n=== EXECUTION PLAN ===\n")
    for s in result.get("plan", {}).get("steps", []):
        print(f"  Step {s.get('step_number', '')}: {s.get('description', '')}")
    print("\n=== EXPLANATION ===\n")
    print(f"  {result.get('explanation', '')}")
    print()


def main() -> None:
    """CLI: python agent.py \"user input here\" """
    if len(sys.argv) < 2:
        print("Usage: python agent.py \"<your goal or task list>\"", file=sys.stderr)
        sys.exit(1)
    user_input = " ".join(sys.argv[1:]).strip()
    if not user_input:
        print("Usage: python agent.py \"<your goal or task list>\"", file=sys.stderr)
        sys.exit(1)
    result = run_agent(user_input)
    print_output(result)


if __name__ == "__main__":
    main()
