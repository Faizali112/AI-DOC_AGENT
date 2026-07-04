"""
Execution stage: walks the plan's task list and produces content for each
section. Each task is executed independently so a single failed LLM call
degrades only that one section (to the offline fallback) rather than
failing the whole document -- fine-grained recovery instead of all-or-nothing.
"""
import logging
import time
from typing import Dict, List, Tuple

from . import fallback
from .llm_client import LLMUnavailableError, generate
from .schemas import ExecutedStep, Plan

logger = logging.getLogger("agent.executor")

SECTION_SYSTEM_PROMPT_TEMPLATE = """You are an autonomous writing agent producing one section \
of a {doc_type} document titled "{title}".

Write clear, professional, business-appropriate content for the section "{heading}".
If the user's request didn't supply specific names, dates, or numbers, invent realistic \
mock data and write it as if it were real -- do not say "[insert name here]" or similar.
Do not repeat the section heading in your answer. Do not use markdown formatting or \
asterisks. Return plain prose and/or short bullet-style lines (starting with "-") \
separated by newlines. Keep it to roughly 3-8 sentences or 4-8 bullet lines."""


def execute_plan(plan: Plan, request_text: str) -> Tuple[Dict[int, str], List[ExecutedStep]]:
    sections: Dict[int, str] = {}
    execution_log: List[ExecutedStep] = []

    for task in plan.tasks:
        start = time.time()
        try:
            system = SECTION_SYSTEM_PROMPT_TEMPLATE.format(
                doc_type=plan.document_type, title=plan.title, heading=task.section_heading
            )
            prompt = f"Original user request: {request_text}\n\nThis section's job: {task.description}"
            result = generate(prompt=prompt, system=system, temperature=0.5)

            sections[task.id] = result.text
            execution_log.append(
                ExecutedStep(
                    task_id=task.id,
                    name=task.name,
                    status="llm_generated",
                    provider=result.provider,
                    duration_seconds=round(time.time() - start, 2),
                )
            )
        except LLMUnavailableError as exc:
            logger.warning("Task %s ('%s') falling back to offline content: %s", task.id, task.name, exc)
            sections[task.id] = fallback.generate_section_content(task.section_heading, request_text, plan.document_type)
            execution_log.append(
                ExecutedStep(
                    task_id=task.id,
                    name=task.name,
                    status="fallback_used",
                    provider="deterministic_fallback",
                    duration_seconds=round(time.time() - start, 2),
                )
            )

    return sections, execution_log
