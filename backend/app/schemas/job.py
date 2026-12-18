"""Job parser output. LLM output models have no defaults so they work with strict JSON schema mode."""
from typing import Literal

from pydantic import BaseModel, Field


class Requirement(BaseModel):
    id: str = Field(description="Stable id like R1, R2, ...")
    text: str = Field(description="The requirement as stated in the posting, short")
    type: Literal["must", "nice"]
    category: Literal["skill", "experience", "language", "education", "certification", "other"]
    how_to_verify: str = Field(description="How a short phone call could clarify this fact")


class LanguageRequirement(BaseModel):
    language: str = Field(description="ISO 639-1 code, e.g. de, en")
    level: str | None = Field(description="Level as stated, e.g. B2, fluent, native")


class JobLogistics(BaseModel):
    start_date: str | None = Field(description="YYYY-MM or YYYY-MM-DD if stated, else free text or null")
    hours_per_week: float | None
    employment_type: Literal["full_time", "part_time", "internship", "freelance"] | None
    work_format: Literal["onsite", "hybrid", "remote"] | None
    location: str | None
    required_languages: list[LanguageRequirement]
    other: list[str]


class JobParsed(BaseModel):
    title: str
    company: str
    location: str | None
    summary: str
    requirements: list[Requirement]
    logistics: JobLogistics
