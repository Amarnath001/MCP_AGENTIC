"""LLM wrapper for task extraction, prioritization, and plan generation. Falls back to rules if no API key."""

import json
import logging
from typing import Any

from config import GEMINI_API_KEY, LLM_PROVIDER, OPENAI_API_KEY, USE_LLM
from schemas import PlanStep, Task

logger = logging.getLogger(__name__)

_client: Any = None
if USE_LLM:
    try:
        if LLM_PROVIDER == "openai" and OPENAI_API_KEY:
            from openai import OpenAI
            _client = OpenAI(api_key=OPENAI_API_KEY)
        elif LLM_PROVIDER == "gemini" and GEMINI_API_KEY:
            import google.generativeai as genai
            genai.configure(api_key=GEMINI_API_KEY)
            _client = genai.GenerativeModel("gemini-2.5-flash-lite")
        else:
            _client = None
    except Exception:
        _client = None
else:
    _client = None


def _call_llm(system: str, user: str) -> str:
    """Call configured LLM and return response text."""
    if not _client:
        return ""
    try:
        if LLM_PROVIDER == "openai":
            r = _client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0.2,
            )
            return (r.choices[0].message.content or "").strip()
        if LLM_PROVIDER == "gemini":
            response = _client.generate_content(
                f"{system}\n\n{user}",
                generation_config={"temperature": 0.2},
            )
            return (response.text or "").strip()
    except Exception as e:
        logger.warning("LLM call failed: %s", e)
        return ""
    return ""


def _normalize_task_dict(t: dict[str, Any]) -> dict[str, Any]:
    """Normalize LLM output to valid Task fields (category, urgency, estimated_minutes)."""
    category = (t.get("category") or "personal").lower().strip()
    if category not in ("work", "school", "personal"):
        if category in ("academic", "study", "exam", "assignment"):
            category = "school"
        elif category in ("job", "professional", "meeting", "demo"):
            category = "work"
        else:
            category = "personal"
    urgency = t.get("urgency", 3)
    try:
        urgency = max(1, min(5, int(urgency)))
    except (TypeError, ValueError):
        urgency = 3
    est = t.get("estimated_minutes", 30)
    try:
        est = max(1, min(480, int(est)))
    except (TypeError, ValueError):
        est = 30
    return {
        "title": str(t.get("title", "")).strip() or "Untitled task",
        "category": category,
        "urgency": urgency,
        "estimated_minutes": est,
    }


def extract_tasks_llm(text: str) -> tuple[list[Task], str]:
    """Use LLM to extract tasks. Returns (tasks, explanation)."""
    system = """You are a task extraction assistant. Given free-form user text, output a JSON object with keys "tasks" and "explanation".
- "tasks": array of objects, each with: title (string), category (exactly one of: work, school, personal), urgency (integer 1-5), estimated_minutes (integer, e.g. 15, 30, 60).
- "explanation": one short sentence of reasoning.
Output only valid JSON, no markdown or code fences."""
    user = f"Extract tasks from this user goal:\n\n{text}"
    out = _call_llm(system, user)
    if not out:
        logger.debug("Extract tasks: LLM returned empty (check API key and network)")
        return [], ""

    try:
        # Strip markdown code block if present
        if "```" in out:
            out = out.split("```")[1]
            if out.startswith("json"):
                out = out[4:]
        data = json.loads(out.strip())
        raw_tasks = data.get("tasks", [])
        if not raw_tasks:
            return [], data.get("explanation", "")
        tasks = [Task(**_normalize_task_dict(t)) for t in raw_tasks]
        explanation = data.get("explanation", "")
        return tasks, explanation
    except json.JSONDecodeError as e:
        logger.warning("Extract tasks: LLM response was not valid JSON: %s", e)
        return [], ""
    except Exception as e:
        logger.warning("Extract tasks: %s", e)
        return [], ""


def prioritize_tasks_llm(tasks: list[Task]) -> tuple[list[Task], str]:
    """Use LLM to prioritize tasks. Returns (ordered tasks, explanation)."""
    if not tasks:
        return [], ""

    system = """You are a prioritization assistant. Given a list of tasks (each with title, category, urgency, estimated_minutes),
output a JSON object with keys "tasks" and "explanation".
- "tasks": the same tasks in prioritized order (most important first). Keep the same structure for each task.
- "explanation": one short sentence explaining the order.
Output only valid JSON, no markdown."""
    user = "Prioritize these tasks (return them in order):\n" + json.dumps(
        [t.model_dump() for t in tasks],
        indent=2,
    )
    out = _call_llm(system, user)
    if not out:
        return tasks, ""

    try:
        if "```" in out:
            out = out.split("```")[1]
            if out.startswith("json"):
                out = out[4:]
        data = json.loads(out.strip())
        ordered = [Task(**t) for t in data.get("tasks", [])]
        explanation = data.get("explanation", "")
        return ordered if ordered else tasks, explanation
    except Exception:
        return tasks, out or ""


def build_plan_llm(tasks: list[Task]) -> tuple[list[PlanStep], str]:
    """Use LLM to build a step-by-step plan. Returns (steps, explanation)."""
    if not tasks:
        return [], ""

    system = """You are a planning assistant. Given a prioritized list of tasks, output a JSON object with keys "steps" and "explanation".
- "steps": array of objects with step_number (1-based int) and description (string).
- "explanation": one short sentence explaining the plan.
Output only valid JSON, no markdown."""
    user = "Create a step-by-step execution plan for these tasks:\n" + json.dumps(
        [t.model_dump() for t in tasks],
        indent=2,
    )
    out = _call_llm(system, user)
    if not out:
        return [PlanStep(step_number=i, description=t.title) for i, t in enumerate(tasks, 1)], ""

    try:
        if "```" in out:
            out = out.split("```")[1]
            if out.startswith("json"):
                out = out[4:]
        data = json.loads(out.strip())
        steps = [PlanStep(**s) for s in data.get("steps", [])]
        explanation = data.get("explanation", "")
        if not steps:
            steps = [PlanStep(step_number=i, description=t.title) for i, t in enumerate(tasks, 1)]
        return steps, explanation
    except Exception:
        return [PlanStep(step_number=i, description=t.title) for i, t in enumerate(tasks, 1)], out or ""
