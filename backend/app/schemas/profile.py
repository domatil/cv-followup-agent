"""Profile builder output: enriched, fact-only candidate profile for HR.

No scores, ratings or recommendations. Differences to the CV are stated as facts.
"""
from typing import Literal

from pydantic import BaseModel, Field


class Quote(BaseModel):
    text: str = Field(description="Verbatim candidate words from the transcript")
    turn_id: str


class VisualEvidence(BaseModel):
    question_id: str
    description: str
    snapshot_url: str | None


class RequirementResult(BaseModel):
    requirement_id: str
    requirement_text: str
    status: Literal["confirmed", "clarified", "not_discussed", "differs_from_cv"]
    facts: list[str] = Field(description="Neutral facts stated by the candidate, no judgement")
    quotes: list[Quote]
    cv_note: str | None
    visual_evidence: list[VisualEvidence]


class GapClarified(BaseModel):
    gap_id: str
    explanation: str
    quotes: list[Quote]


class ClaimClarified(BaseModel):
    claim_id: str
    explanation: str
    quotes: list[Quote]


class CVDifference(BaseModel):
    topic: str
    cv_says: str
    candidate_said: str
    quotes: list[Quote]


class LanguageSegment(BaseModel):
    language: str
    took_place: bool
    questions_answered: int
    quotes: list[Quote]


class ProfileLogistics(BaseModel):
    earliest_start_text: str | None
    earliest_start_date: str | None = Field(description="YYYY-MM-DD, best normalisation of the stated start")
    hours_per_week: float | None
    work_format_note: str | None
    languages_used_in_call: list[str]
    language_segment: LanguageSegment | None
    other: list[str]


class EnrichedProfile(BaseModel):
    requirements: list[RequirementResult]
    gaps_clarified: list[GapClarified]
    vague_claims_clarified: list[ClaimClarified]
    differences_from_cv: list[CVDifference]
    logistics: ProfileLogistics
    open_points: list[str] = Field(description="Topics not discussed that HR may want to follow up on")
