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
    # Terminal UI status when it is outside the call state machine (INCOMPLETE, POOLED, HIRED, ...).
    terminal_status: str | None = None
    source: str | None = None
    slug: str | None = None
    assignee_id: str | None = None
    duplicate_cluster_id: str | None = None
    cv_file_name: str | None = None
    open_points_ack_at: datetime | None = None
    open_points_ack_by: str | None = None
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
    kind: str = "answer"  # answer | cv_difference | logistics
    summary: str = ""
    quote: str | None = None
    language: str | None = None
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
    action: str  # invite | reject | pool (manual HR action only)
    decided_by: str = "HR"
    note: str | None = None
    reason_codes: list | None = Field(default=None, sa_column=Column(JSON))
    profile_version: str | None = None
    override_open_points: bool = False
    override_reason: str | None = None
    created_at: datetime = Field(default_factory=now)


class ActivityEventRow(SQLModel, table=True):
    __tablename__ = "activity_events"
    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidates.id", index=True)
    occurred_at: datetime = Field(default_factory=now)
    actor_type: str  # human | system | agent
    actor_id: str
    event_type: str
    payload: dict = Field(default_factory=dict, sa_column=Column(JSON))


class InternalNoteRow(SQLModel, table=True):
    __tablename__ = "internal_notes"
    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidates.id", index=True)
    body: str
    author_id: str = "HR"
    created_at: datetime = Field(default_factory=now)


class CommMessageRow(SQLModel, table=True):
    __tablename__ = "comm_messages"
    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidates.id", index=True)
    channel: str = "email"
    template_id: str
    subject: str
    body: str
    status: str = "sent_stub"
    created_at: datetime = Field(default_factory=now)
    sent_at: datetime | None = None


class InterviewRoundRow(SQLModel, table=True):
    __tablename__ = "interview_rounds"
    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidates.id", index=True)
    scheduled_at: str | None = None
    location: str | None = None
    interviewers: list = Field(default_factory=list, sa_column=Column(JSON))
    status: str = "planned"
    outcome: str | None = None
    notes: str | None = None
    updated_at: datetime = Field(default_factory=now)


class OfferRow(SQLModel, table=True):
    __tablename__ = "offers"
    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidates.id", index=True)
    title: str = ""
    salary_text: str = ""
    start_date: str | None = None
    status: str = "draft"
    updated_at: datetime = Field(default_factory=now)
