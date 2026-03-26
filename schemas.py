"""MCP and domain schemas for task extraction, prioritization, and planning."""

from pydantic import BaseModel, Field


# ----- MCP / domain types -----


class Task(BaseModel):
    """A single task with metadata for prioritization and planning."""

    title: str = Field(description="Short task title")
    category: str = Field(
        description="One of: work, school, personal",
        pattern="^(work|school|personal)$",
    )
    urgency: int = Field(
        ge=1,
        le=5,
        description="Urgency from 1 (low) to 5 (critical)",
    )
    estimated_minutes: int = Field(
        ge=1,
        le=480,
        description="Rough estimate in minutes",
    )


class PlanStep(BaseModel):
    """A single step in an execution plan."""

    step_number: int = Field(ge=1, description="1-based step index")
    description: str = Field(description="What to do in this step")


# ----- Tool result wrappers (for MCP tool schemas) -----


class ExtractTasksResult(BaseModel):
    """Result of extract_tasks tool."""

    tasks: list[Task] = Field(description="Extracted tasks")
    explanation: str = Field(default="", description="Optional reasoning")


class PrioritizeTasksResult(BaseModel):
    """Result of prioritize_tasks tool."""

    tasks: list[Task] = Field(description="Tasks in prioritized order")
    explanation: str = Field(default="", description="Reasoning for order")


class BuildPlanResult(BaseModel):
    """Result of build_plan tool."""

    steps: list[PlanStep] = Field(description="Step-by-step execution plan")
    explanation: str = Field(default="", description="Reasoning for the plan")
