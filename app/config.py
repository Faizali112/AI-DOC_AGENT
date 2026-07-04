"""
Centralized configuration, loaded from environment variables / .env file.
Keeping this in one place makes it obvious what's tunable without digging
through the codebase, and makes the retry/fallback behavior configurable
for the demo (e.g. lower MAX_RETRIES to make fallback trigger faster on video).
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    # Primary LLM provider: Groq (free tier, OpenAI-compatible chat completions API)
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    # Secondary/local LLM provider: Ollama (optional). If OLLAMA_BASE_URL is set,
    # it is used as a fallback provider before we drop to the offline templates.
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3.1")

    # Retry / backoff tuning
    MAX_RETRIES: int = int(os.getenv("MAX_RETRIES", "3"))
    RETRY_BASE_SECONDS: float = float(os.getenv("RETRY_BASE_SECONDS", "0.75"))
    LLM_TIMEOUT_SECONDS: int = int(os.getenv("LLM_TIMEOUT_SECONDS", "30"))

    # Output
    OUTPUT_DIR: str = os.getenv("OUTPUT_DIR", "output")


settings = Settings()
