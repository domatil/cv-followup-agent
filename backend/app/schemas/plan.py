"""Planner output: a personalized ~5 minute interview plan.

cv_status only records whether the CV covers a requirement. It is not a score.
"""
from typing import Literal

from pydantic import BaseModel, Field


class RequirementCoverage(BaseModel):
    requirement_id: str
    cv_status: Literal["confirmed", "unclear", "missing"]
    cv_evidence: str | None = Field(description="Short pointer to where the CV covers it, null if missing")
    note: str = Field(description="Neutral, factual note on what is unclear or missing")


class ShowRequest(BaseModel):
    prompt: str = Field(description="What the agent asks the candidate to show on screen")
    what_to_show: Literal["screen", "document"]


class Question(BaseModel):
    id: str = Field(description="Q1, Q2, ...")
    requirement_id: str | None
    source: Literal["requirement", "gap", "vague_claim", "inconsistency"]
    source_ref: str | None = Field(description="Gap/claim/inconsistency id like G1, V1, I1")
    question: str = Field(description="Short, polite, strictly job-related question")
    follow_up_if: str | None
    follow_up: str | None
    max_seconds: int
    language: Literal["en", "de"]
    show_request: ShowRequest | None = Field(
        description="Only for at most one question: ask the candidate to share their screen to show a concrete work result"
    )


class LanguageCheck(BaseModel):
    language: Literal["de", "en"]
    requirement_id: str | None
    switch_before_question_id: str
    transition_line: str


class LogisticsQuestion(BaseModel):
    id: str = Field(description="L1, L2, ...")
    topic: Literal["start_date", "hours", "work_format", "location", "other"]
    question: str


class PlannerOutput(BaseModel):
    """What the LLM generates."""

    requirement_coverage: list[RequirementCoverage]
    questions: list[Question]
    language_check: LanguageCheck | None
    logistics_questions: list[LogisticsQuestion]


class InterviewPlan(PlannerOutput):
    """Stored plan: LLM output plus fixed opening/closing and guardrail log."""

    opening: str
    consent_question: str
    closing: str
    estimated_minutes: int = 5
    removed_by_guardrail: list[dict] = []
