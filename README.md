# MCP Task Planning Agent

A small **MCP-based agent** that converts free-form user goals into structured tasks, a prioritized order, and a step-by-step execution plan. Built with the [Model Context Protocol (MCP)](https://modelcontextprotocol.io) for tool exposure and agent orchestration.

## What is MCP?

The **Model Context Protocol (MCP)** is a standard way for applications to expose **tools**, **resources**, and **prompts** to LLM clients. Think of it like a web API designed for LLM interactions:

- **Tools** — actions the LLM (or agent) can call, e.g. `extract_tasks`, `prioritize_tasks`, `build_plan`.
- **Resources** — data the client can read (not used in this minimal project).
- **Prompts** — reusable templates (not used here).

This project implements an **MCP server** that exposes three tools, and an **agent** that uses MCP tool calling to run the full pipeline (extract → prioritize → plan) and return a structured result plus explanation.

## Architecture (ASCII)

```
┌─────────────────────────────────────────────────────────────────┐
│  User input: "I need to finish my ML assignment, email my        │
│  professor, and prep for tomorrow's demo."                       │
└─────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────┐
│  AGENT (agent.py)                                                │
│  - Connects to MCP server (stdio or HTTP)                        │
│  - Calls tools in order: extract_tasks → prioritize_tasks        │
│    → build_plan                                                  │
│  - Aggregates result + explanation                               │
└─────────────────────────────────────────────────────────────────┘
        │                    │                    │
        ▼                    ▼                    ▼
┌───────────────┐   ┌───────────────┐   ┌───────────────┐
│ extract_tasks │   │prioritize_tasks│   │  build_plan   │
│   (text)      │   │   (tasks)     │   │   (tasks)     │
└───────┬───────┘   └───────┬───────┘   └───────┬───────┘
        │                   │                   │
        └───────────────────┼───────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│  MCP SERVER (server.py)                                          │
│  - LLM (OpenAI/Gemini) if API key set; else rule-based fallback  │
│  - Returns: Task list, prioritized list, PlanStep list           │
└─────────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│  OUTPUT: Structured tasks, prioritized order, execution plan,    │
│          and short explanation of reasoning                      │
└─────────────────────────────────────────────────────────────────┘
```

## Project structure

```
mcp-task-agent/
├── server.py        # MCP server + tools (extract_tasks, prioritize_tasks, build_plan)
├── agent.py         # Agent loop + CLI (orchestrates via MCP tool calls)
├── schemas.py       # Pydantic: Task, PlanStep, result types
├── llm.py           # Optional LLM (OpenAI/Gemini) for extraction/planning
├── rules.py         # Fallback: rule-based extraction and prioritization
├── config.py        # Env and USE_LLM
├── app.py           # FastAPI app (optional /mcp mount + POST /plan)
├── README.md
└── requirements.txt
```

## How to run

### 1. Use a virtual environment (recommended)

Your system `python3` may not have the project dependencies. Use a venv:

```bash
cd mcp-task-agent
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

If you hit SSL errors with pip, try:

```bash
.venv/bin/pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt
```

### 2. Run the agent

**Option A — use the run script (uses .venv if present):**

```bash
./run.sh "Study, get groceries, meditate"
```

**Option B — call the venv Python directly:**

```bash
.venv/bin/python agent.py "Study, get groceries, meditate"
```

**Option C — activate the venv, then run:**

```bash
source .venv/bin/activate
python agent.py "Study, get groceries, meditate"
```

Do **not** run `python3 agent.py ...` unless that Python already has `pydantic` and `python-dotenv` installed (e.g. you activated the venv first).

Optional (for LLM-backed extraction/planning):

```bash
.venv/bin/pip install openai        # and set OPENAI_API_KEY
# or
.venv/bin/pip install google-generativeai   # and set GEMINI_API_KEY
```

Output when you run the agent:

- **Extracted tasks** (title, category, urgency, estimated_minutes)
- **Prioritized order**
- **Execution plan** (step-by-step)
- **Explanation** (reasoning)

The agent uses **MCP tool calling** when the `mcp` package is installed (it spawns the server and calls the three tools). If `mcp` is not installed, it falls back to an in-process pipeline so you can still run the flow without MCP.

### 3. MCP server only (stdio)

```bash
python server.py
```

List/call tools via any MCP client (e.g. MCP Inspector, Claude Code) connecting over stdio to this process.

### 4. MCP server over HTTP

```bash
python server.py --http
```

Then connect to `http://localhost:8000/mcp` (or the printed URL) with an MCP client.

### 5. FastAPI app (REST + optional MCP mount)

```bash
uvicorn app:app --reload
```

- **POST /plan** — body: `{"text": "your goal here"}` → returns tasks + plan + explanation.
- **/mcp** — MCP protocol (if the SDK’s `streamable_http_app` is mounted).

## Example prompts

- *"I need to finish my ML assignment, email my professor, and prep for tomorrow's demo."*
- *"Buy groceries, call mom, and finish the quarterly report by 5pm."*
- *"Study for the exam, do laundry, and schedule a dentist appointment."*

## MCP schema (types)

- **Task**: `title`, `category` (work | school | personal), `urgency` (1–5), `estimated_minutes`
- **PlanStep**: `step_number`, `description`

Tools:

- `extract_tasks(text: str)` → list of tasks + explanation  
- `prioritize_tasks(tasks: list)` → ordered tasks + explanation  
- `build_plan(tasks: list)` → steps + explanation  

## Limitations

- **No API key**: Uses rule-based extraction and deterministic priority (deadlines > communication > work > school > personal). No LLM reasoning.
- **Simple categories**: Only work, school, personal.
- **Single pipeline**: Agent always runs extract → prioritize → build_plan; no branching or user-in-the-loop in this minimal version.
- **MCP dependency**: Full MCP tool-calling flow requires `pip install "mcp[cli]"`. Without it, the CLI still works via the direct (in-process) pipeline.

## Future improvements

- Add more categories and urgency rules.
- Support user confirmation or editing of tasks before prioritization.
- Add a “refine” tool to adjust the plan.
- Persist plans or export to calendar/todo formats.
- Use MCP resources to load context (e.g. calendar, existing tasks) before planning.
