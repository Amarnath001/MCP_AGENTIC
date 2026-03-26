"""Configuration and environment for MCP Task Planning Agent."""

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass


def get_env(key: str, default: str | None = None) -> str | None:
    """Return environment variable or default."""
    return os.environ.get(key, default)


# Optional API keys for LLM-backed extraction/planning
OPENAI_API_KEY: str | None = get_env("OPENAI_API_KEY")
GEMINI_API_KEY: str | None = get_env("GEMINI_API_KEY")

# Use LLM if any key is set
USE_LLM: bool = bool(OPENAI_API_KEY or GEMINI_API_KEY)

# Default provider when both are set
LLM_PROVIDER: str = "openai" if OPENAI_API_KEY else "gemini" if GEMINI_API_KEY else "none"
