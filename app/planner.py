"""
Planning stage: turns a free-text request into a structured Plan (document
type + title + assumptions + ordered task list). This is where the agent's
"autonomous decision-making" lives -- it decides what kind of document to
produce and how to break the work into sections, without the caller
specifying either.
"""
import json
import logging
import re

from pydantic import ValidationError

from . import fallback
from .llm_client import LLMUnavailableError, generate
from .schemas import Plan

logger = logging.getLogger("agent.planner")

PLANNER_SYSTEM_PROMPT = """You are an autonomous planning agent for a document-generation system.

Given a user's natural language request, you must:
1. Decide what KIND of business document best satisfies the request. Use one of:
   proposal, meeting_minutes, project_plan, business_report, technical_design, sop, product_spec.
   If none fit well, invent a short snake_case type name that does.
2. If the request is ambiguous, incomplete, or has conflicting requirements, do NOT ask
   for clarification. Instead, make reasonable assumptions and record each one explicitly
   in the "assumptions" list so the reader knows what you decided on their behalf.
3. Break the work into 4 to 7 concrete tasks. Each task produces exactly ONE section of
   the final document, in the order they should appear.

Respond with ONLY valid JSON and nothing else -- no markdown code fences, no commentary,
no leading/trailing text. Match this exact schema:

{
  "document_type": "string, snake_case",
  "title": "string, human readable document title",
  "assumptions": ["string", "..."],
  "tasks": [
    {"id": 1, "name": "short_snake_case_name", "section_heading": "Heading As Shown In Document", "description": "1-2 sentences on what this section must contain"}
  ]
}"""


def _extract_json(text: str) -> dict:
    """LLMs sometimes wrap JSON in markdown fences or add stray text around
    it despite instructions. Strip fences, then take the substring between
    the first '{' and the last '}' so we're resilient to minor formatting
    drift instead of failing the whole plan on a cosmetic issue."""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()

    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON object found in planner output")
    return json.loads(cleaned[start:end + 1])


def create_plan(user_request: str) -> Plan:
    """Ask the LLM to plan; fall back to the deterministic planner if the
    LLM is unavailable OR returns something we can't parse/validate. Both
    failure modes are treated the same way: degrade, don't crash."""
    try:
        result = generate(
            prompt=f"User request:\n{user_request}",
            system=PLANNER_SYSTEM_PROMPT,
            temperature=0.3,
        )
        raw = _extract_json(result.text)
        raw["source"] = "llm"
        plan = Plan(**raw)
        logger.info("Plan created via provider=%s with %s tasks", result.provider, len(plan.tasks))
        return plan
    except (LLMUnavailableError, ValueError, ValidationError, json.JSONDecodeError, KeyError, TypeError) as exc:
        logger.warning("LLM planning failed (%s: %s) -- using deterministic fallback planner", type(exc).__name__, exc)
        return fallback.build_plan(user_request)
