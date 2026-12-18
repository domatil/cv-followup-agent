"""CV parser output.

The LLM produces CVExtraction. Gaps are then computed deterministically in
services/dates.py and the two are merged into CVProfile.
Protected personal data (date of birth, photo, nationality, marital status,
children, religion, health) is never extracted.
"""
from pydantic import BaseModel, Field


class CandidateContact(BaseModel):
    full_name: str
    email: str | None
    phone: str | None
    location: str | None = Field(description="City only")


class Experience(BaseModel):
    id: str = Field(description="E1, E2, ... in CV order")
    company: str
    role: str
    start: str | None = Field(description="YYYY-MM")
    end: str | None = Field(description="YYYY-MM or 'present'")
    description: str
    skills_mentioned: list[str]


class Education(BaseModel):
    id: str = Field(description="ED1, ED2, ...")
    institution: str
    degree: str
    field: str | None
    start: str | None = Field(description="YYYY-MM")
    end: str | None = Field(description="YYYY-MM or 'present'")


class Skill(BaseModel):
    name: str
    context: str | None = Field(description="Where/how it was used according to the CV, null if no context given")
    experience_ids: list[str]


class LanguageSkill(BaseModel):
    language: str = Field(description="ISO 639-1 code")
    stated_level: str | None


class VagueClaim(BaseModel):
    id: str = Field(description="V1, V2, ...")
    text: str = Field(description="The claim as written in the CV")
    why_unclear: str = Field(description="What concrete detail is missing (project, duration, level, scope)")


class Inconsistency(BaseModel):
    id: str = Field(description="I1, I2, ...")
    description: str = Field(description="Neutral description of the two statements that do not match")
    refs: list[str]


class CVExtraction(BaseModel):
    candidate: CandidateContact
    experience: list[Experience]
    education: list[Education]
    skills: list[Skill]
    languages: list[LanguageSkill]
    certifications: list[str]
    vague_claims: list[VagueClaim]
    inconsistencies: list[Inconsistency]


class Gap(BaseModel):
    id: str
    start: str  # YYYY-MM, first month without activity
    end: str  # YYYY-MM, last month without activity, or "present"
    months: int
    after: str | None  # id of entry before the gap
    before: str | None  # id of entry after the gap


class CVProfile(CVExtraction):
    gaps: list[Gap] = []
