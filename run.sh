#!/usr/bin/env bash
# Run the agent using the project venv (so pydantic etc. are available).
cd "$(dirname "$0")"
if [ -d ".venv" ]; then
  .venv/bin/python agent.py "$@"
else
  echo "No .venv found. Create one and install deps:"
  echo "  python3 -m venv .venv"
  echo "  .venv/bin/pip install -r requirements.txt"
  echo "Then run: .venv/bin/python agent.py \"your goal here\""
  exit 1
fi
