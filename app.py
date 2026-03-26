"""
FastAPI app: optional MCP mount at /mcp and REST endpoint for the agent.
Run with: uvicorn app:app --reload
"""

from fastapi import FastAPI
from pydantic import BaseModel

from agent import run_agent

app = FastAPI(
    title="MCP Task Planning Agent",
    description="Convert free-form goals into structured tasks and execution plans.",
)

# Optional: mount MCP server if the SDK provides streamable HTTP app
try:
    from server import _mcp
    if _mcp is not None and hasattr(_mcp, "streamable_http_app"):
        mcp_app = _mcp.streamable_http_app()
        app.mount("/mcp", mcp_app)
except Exception:
    pass


class PlanRequest(BaseModel):
    """Request body for /plan."""

    text: str


@app.get("/")
def root() -> dict:
    """Health and info."""
    return {
        "service": "MCP Task Planning Agent",
        "endpoints": {
            "POST /plan": "Submit free-form goal, get tasks + plan",
            "/mcp": "MCP protocol (if mounted)",
        },
    }


@app.post("/plan")
def plan(request: PlanRequest) -> dict:
    """Run the agent on the given text; returns structured tasks, order, and plan."""
    return run_agent(request.text)
