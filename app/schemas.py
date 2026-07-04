"""
All data contracts for the agent live here. Keeping Task/Plan/AgentResponse
as pydantic models (instead of dicts) gives us free validation, so a
malformed LLM plan or a bad client request fails fast with a clear error
instead of causing a cryptic KeyError three modules deep.
"""
from typing import List
from pydantic import BaseModel, Field, field_validator


class AgentRequest(BaseModel):
    """Incoming request body for POST /agent."""
    request: str = Field(..., min_length=5, max_length=3000)

    @field_validator("request")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("request must not be blank or whitespace-only")
        return v.strip()


class Task(BaseModel):
    """A single unit of work in the agent's self-generated plan."""
    id: int
    name: str
    section_heading: str
    description: str


class Plan(BaseModel):
    """The agent's autonomously generated execution plan."""
    document_type: str
    title: str
    assumptions: List[str] = Field(default_factory=list)
    tasks: List[Task]
    source: str = "llm"  # "llm" or "fallback" -- which planner produced this


class ExecutedStep(BaseModel):
    """A record of how one task was actually carried out, for transparency."""
    task_id: int
    name: str
    status: str  # "llm_generated" or "fallback_used"
    provider: str  # "groq" | "ollama" | "deterministic_fallback"
    duration_seconds: float


class AgentResponse(BaseModel):
    """Response body for POST /agent."""
    status: str
    message: str
    document_type: str
    title: str
    assumptions: List[str]
    plan: Plan
    execution_log: List[ExecutedStep]
    download_url: str
    filename: str
