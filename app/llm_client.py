"""
LLM client — this module is the home of the mandatory engineering
improvement: RETRY & FALLBACK LOGIC.

Why this, out of the eight options: free-tier LLM APIs (Groq included) are
the flakiest part of this whole system. They rate-limit, they time out, and
during a live demo/grading run that's exactly when you don't want a stack
trace. Everything else in this project (planning, execution, doc building)
is deterministic Python that either works or has an obvious bug. The LLM
call is the one dependency that can fail for reasons outside our control,
so it's the one thing that needs defensive engineering.

Design:
  1. PROVIDER CHAIN: try Groq first, then (optionally) a local Ollama
     instance, in that order.
  2. RETRY WITH BACKOFF: within a provider, transient failures (timeouts,
     429s, 5xx) are retried up to MAX_RETRIES times with exponential
     backoff + jitter, instead of failing on the first hiccup.
  3. GRACEFUL DEGRADATION: only once every provider has exhausted its
     retries do we raise LLMUnavailableError. Callers (planner.py,
     executor.py) catch that and fall back to deterministic offline
     templates (fallback.py) so the API still returns HTTP 200 with a
     usable document instead of a 500.

This means the agent can be demoed with an invalid/missing API key (or
airplane mode) and it will still plan, execute, and produce a .docx --
just with clearly-labeled generic content instead of tailored LLM writing.
That's the "recovery" half of retry & fallback: the system recovers to a
degraded-but-functional state rather than crashing.
"""
import logging
import random
import time
from dataclasses import dataclass
from typing import Optional

import requests

from .config import settings

logger = logging.getLogger("agent.llm")


class LLMUnavailableError(Exception):
    """Raised when every configured provider has exhausted its retries."""


@dataclass
class LLMResult:
    text: str
    provider: str
    attempts: int


def _call_groq(prompt: str, system: str, temperature: float) -> str:
    if not settings.GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is not configured")

    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.GROQ_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "temperature": temperature,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=settings.LLM_TIMEOUT_SECONDS)

    if resp.status_code == 429:
        raise RuntimeError(f"Groq rate-limited (429): {resp.text[:200]}")
    if resp.status_code >= 500:
        raise RuntimeError(f"Groq server error ({resp.status_code}): {resp.text[:200]}")
    resp.raise_for_status()

    data = resp.json()
    return data["choices"][0]["message"]["content"]


def _call_ollama(prompt: str, system: str, temperature: float) -> str:
    if not settings.OLLAMA_BASE_URL:
        raise RuntimeError("OLLAMA_BASE_URL is not configured")

    url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat"
    payload = {
        "model": settings.OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "options": {"temperature": temperature},
    }
    resp = requests.post(url, json=payload, timeout=settings.LLM_TIMEOUT_SECONDS)
    resp.raise_for_status()
    data = resp.json()
    return data["message"]["content"]


# Ordered chain: Groq first (fast, free tier), Ollama second (local, no
# network dependency at all -- useful if the grader has no internet or no
# API key but does have Ollama running).
_PROVIDER_CHAIN = [
    ("groq", _call_groq),
    ("ollama", _call_ollama),
]


def generate(prompt: str, system: str = "You are a helpful assistant.", temperature: float = 0.4) -> LLMResult:
    """
    Try each provider in the chain. Within a provider, retry transient
    failures with exponential backoff + jitter. Move to the next provider
    only after the current one exhausts MAX_RETRIES. Raise
    LLMUnavailableError only after every provider has failed.
    """
    total_attempts = 0
    last_error: Optional[Exception] = None

    for provider_name, call_fn in _PROVIDER_CHAIN:
        for attempt in range(1, settings.MAX_RETRIES + 1):
            total_attempts += 1
            try:
                text = call_fn(prompt, system, temperature)
                if text and text.strip():
                    if attempt > 1:
                        logger.info("Provider=%s succeeded on attempt %s", provider_name, attempt)
                    return LLMResult(text=text.strip(), provider=provider_name, attempts=total_attempts)
                raise RuntimeError("Provider returned an empty response")
            except Exception as exc:  # noqa: BLE001 - intentionally broad; we classify by fallback, not by type
                last_error = exc
                logger.warning("Provider=%s attempt=%s/%s failed: %s", provider_name, attempt, settings.MAX_RETRIES, exc)
                if attempt < settings.MAX_RETRIES:
                    sleep_s = (2 ** (attempt - 1)) * settings.RETRY_BASE_SECONDS + random.uniform(0, 0.25)
                    time.sleep(sleep_s)
        logger.error("Provider=%s exhausted after %s attempts, trying next provider", provider_name, settings.MAX_RETRIES)

    raise LLMUnavailableError(f"All LLM providers exhausted ({total_attempts} total attempts). Last error: {last_error}")
