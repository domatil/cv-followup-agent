"""SQLite tables. Agent outputs are stored as JSON columns (validated by the Pydantic schemas)."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


def now() -> datetime:
    return datetime.now(timezone.utc)


class Job(SQLModel, table=True):
    __tablename__ = "jobs"
    id: int | None = Field(default=None, primary_key=True)
    title: str = ""
    company: str = ""
    raw_text: str
    source_url: str | None = None
    parsed_json: dict | None = Field(default=None, sa_column=Column(JSON))
    langfuse_trace_url: str | None = None
    created_at: datetime = Field(default_factory=now)


class Candidate(SQLModel, table=True):
    __tablename__ = "candidates"
    id: int | None = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="jobs.id", index=True)
    name: str = ""
    email: str | None = None
    phone: str | None = None
    cv_pdf_path: str | None = None
    cv_text: str = ""
    cv_json: dict | None = Field(default=None, sa_column=Column(JSON))
    status: str = "NEW"
    retry_count: int = 0
    langfuse_trace_url: str | None = None
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class InterviewPlanRow(SQLModel, table=True):
    __tablename__ = "interview_plans"
    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidates.id", index=True)
    plan_json: dict = Field(sa_column=Column(JSON))
    langfuse_trace_url: str | None = None
    created_at: datetime = Field(default_factory=now)


class Call(SQLModel, table=True):
    __tablename__ = "calls"
    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidates.id", index=True)
    plan_id: int = Field(foreign_key="interview_plans.id")
    token: str = Field(index=True, unique=True)  # secret part of the call link
    provider: str = "text"
    status: str = "CREATED"  # CREATED | IN_PROGRESS | ENDED
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_s: float | None = None
    transcript_json: list | None = Field(default=None, sa_column=Column(JSON))
    audio_url: str | None = None
    end_reason: str | None = None
    langfuse_trace_url: str | None = None
    created_at: datetime = Field(default_factory=now)


class Answer(SQLModel, table=True):
    __tablename__ = "answers"
    id: int | None = Field(default=None, primary_key=True)
    call_id: int = Field(foreign_key="calls.id", index=True)
    question_id: str
    kind: str = "answer"  # answer | visual_evidence | cv_difference | logistics
    summary: str = ""
    quote: str | None = None
    language: str | None = None
    snapshot_url: str | None = None
    extra_json: dict | None = Field(default=None, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=now)


class EnrichedProfileRow(SQLModel, table=True):
    __tablename__ = "enriched_profiles"
    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidates.id", index=True)
    call_id: int = Field(foreign_key="calls.id")
    profile_json: dict = Field(sa_column=Column(JSON))
    guardrail_report: dict | None = Field(default=None, sa_column=Column(JSON))
    langfuse_trace_url: str | None = None
    created_at: datetime = Field(default_factory=now)


class Decision(SQLModel, table=True):
    __tablename__ = "decisions"
    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidates.id", index=True)
    action: str  # invite | reject (manual HR action only)
    decided_by: str = "HR"
    note: str | None = None
    created_at: datetime = Field(default_factory=now)
