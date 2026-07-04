"""
FastAPI entrypoint. Orchestrates: validate -> plan -> execute -> build doc
-> respond. Each stage is wrapped so a failure produces a clean HTTP error
with context instead of an unhandled 500 traceback -- request validation
guardrails (via AgentRequest) plus explicit stage-level error handling.

Run with:
    uvicorn app.main:app --reload
"""
import logging
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from .config import settings
from .document_builder import build_document
from .executor import execute_plan
from .planner import create_plan
from .schemas import AgentRequest, AgentResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("agent.api")

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(
    title="Autonomous Document Agent",
    description=(
        "Accepts a natural-language request, autonomously plans the tasks needed to "
        "fulfil it, executes each step, and returns a generated Word document."
    ),
    version="1.0.0",
)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def index():
    """Simple one-box UI: type a request, click one button, get a .docx
    download automatically. This is the easiest way to demo the agent --
    Swagger's /docs is still available for anyone who wants the raw API."""
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/health")
def health():
    """Quick check of which LLM providers are configured -- handy for the demo
    to show the fallback chain before intentionally breaking it on camera."""
    return {
        "status": "ok",
        "groq_configured": bool(settings.GROQ_API_KEY),
        "ollama_configured": bool(settings.OLLAMA_BASE_URL),
        "max_retries": settings.MAX_RETRIES,
    }


@app.post("/agent", response_model=AgentResponse)
def run_agent(payload: AgentRequest):
    request_text = payload.request  # already validated & trimmed by AgentRequest
    logger.info("Received request: %s", request_text[:120])

    try:
        plan = create_plan(request_text)
    except Exception as exc:  # planner.py already falls back internally; this is a last resort
        logger.exception("Planning failed unexpectedly")
        raise HTTPException(status_code=500, detail=f"Planning failed: {exc}") from exc

    try:
        sections, execution_log = execute_plan(plan, request_text)
    except Exception as exc:  # executor.py already falls back per-task; this is a last resort
        logger.exception("Execution failed unexpectedly")
        raise HTTPException(status_code=500, detail=f"Execution failed: {exc}") from exc

    try:
        _filepath, filename = build_document(plan, sections)
    except Exception as exc:
        logger.exception("Document generation failed")
        raise HTTPException(status_code=500, detail=f"Document generation failed: {exc}") from exc

    fallback_used = plan.source == "fallback" or any(s.status == "fallback_used" for s in execution_log)
    degraded_note = (
        " Note: one or more steps used offline fallback content because no LLM provider "
        "was reachable." if fallback_used else ""
    )

    return AgentResponse(
        status="success",
        message=f"Generated a {plan.document_type.replace('_', ' ')} with {len(plan.tasks)} sections.{degraded_note}",
        document_type=plan.document_type,
        title=plan.title,
        assumptions=plan.assumptions,
        plan=plan,
        execution_log=execution_log,
        download_url=f"/download/{filename}",
        filename=filename,
    )


@app.get("/download/{filename}")
def download(filename: str):
    # os.path.basename strips any path components a caller might sneak into
    # the filename, so this can't be used to read arbitrary files on disk.
    safe_name = os.path.basename(filename)
    filepath = os.path.join(settings.OUTPUT_DIR, safe_name)
    if not os.path.isfile(filepath):
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        filepath,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=safe_name,
    )
