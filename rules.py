"""Rule-based fallback for task extraction and prioritization when no LLM is configured."""

import re
from typing import Any

from schemas import PlanStep, Task


# Keywords that suggest category
CATEGORY_KEYWORDS = {
    "work": ["work", "job", "project", "meeting", "demo", "deadline", "client", "report"],
    "school": ["assignment", "homework", "professor", "class", "exam", "study", "course", "ML assignment"],
    "personal": ["email", "prep", "prep for", "personal", "family", "health"],
}


def _infer_category(title: str) -> str:
    """Infer category from task title (work > school > personal by first match)."""
    lower = title.lower()
    for cat, keywords in [("work", CATEGORY_KEYWORDS["work"]), ("school", CATEGORY_KEYWORDS["school"]), ("personal", CATEGORY_KEYWORDS["personal"])]:
        if any(kw in lower for kw in keywords):
            return cat
    return "personal"


def _infer_urgency(title: str, category: str) -> int:
    """Simple urgency: deadlines/demo > communication > rest."""
    lower = title.lower()
    if any(x in lower for x in ["deadline", "demo", "exam", "due"]):
        return 5
    if any(x in lower for x in ["email", "professor", "meeting"]):
        return 4
    if category == "school":
        return 4
    if category == "work":
        return 3
    return 2


def _estimate_minutes(title: str) -> int:
    """Rough estimate by keywords; default 30 if no match."""
    lower = title.lower()
    # Long / focused work
    if "assignment" in lower or "exam" in lower or "project" in lower:
        return 60
    if "study" in lower or "read" in lower:
        return 45
    # Short / communication
    if "email" in lower or "message" in lower or "call" in lower:
        return 15
    # Prep / presentation
    if "prep" in lower or "demo" in lower:
        return 45
    # Errands / physical
    if "grocer" in lower or "shop" in lower:
        return 45
    # Wellness / short activities
    if "meditate" in lower or "exercise" in lower or "work out" in lower:
        return 20
    return 30


def extract_tasks_rulebased(text: str) -> list[dict[str, Any]]:
    """
    Extract tasks from free-form text using regex and keyword splitting.
    Returns list of dicts suitable for Task model construction.
    """
    if not text or not text.strip():
        return []

    # Split on common conjunctions and commas
    parts = re.split(r"\s*,|\s+and\s+|\s+then\s+|\s*;\s*", text, flags=re.IGNORECASE)
    tasks = []
    seen = set()

    for raw in parts:
        raw = raw.strip()
        if not raw or len(raw) < 3:
            continue
        # Normalize for dedup
        key = raw.lower()[:50]
        if key in seen:
            continue
        seen.add(key)

        category = _infer_category(raw)
        urgency = _infer_urgency(raw, category)
        est = _estimate_minutes(raw)

        tasks.append({
            "title": raw,
            "category": category,
            "urgency": urgency,
            "estimated_minutes": est,
        })

    return tasks


def prioritize_tasks_rulebased(tasks: list[Task] | list[dict[str, Any]]) -> list[Task]:
    """
    Deterministic priority: deadlines > communication > work > school > personal.
    Within same priority, higher urgency first, then longer estimated time.
    """
    if not tasks:
        return []

    def to_task(t: Task | dict) -> Task:
        if isinstance(t, Task):
            return t
        return Task(**t)

    ordered = [to_task(t) for t in tasks]

    def sort_key(t: Task) -> tuple[int, int, int]:
        # Lower is higher priority: urgency tier (1=highest), then -urgency, then -minutes
        if t.urgency >= 5:
            tier = 0
        elif "email" in t.title.lower() or "professor" in t.title.lower():
            tier = 1
        elif t.category == "work":
            tier = 2
        elif t.category == "school":
            tier = 3
        else:
            tier = 4
        return (tier, -t.urgency, -t.estimated_minutes)

    ordered.sort(key=sort_key)
    return ordered


def build_plan_rulebased(tasks: list[Task]) -> list[PlanStep]:
    """Build a linear step-by-step plan from prioritized tasks."""
    steps = []
    for i, t in enumerate(tasks, start=1):
        steps.append(PlanStep(step_number=i, description=t.title))
    return steps
