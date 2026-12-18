"""Orchestration: job -> candidates -> plan -> call -> profile -> HR decision."""
import logging
import secrets
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError
from sqlmodel import Session, select

from ..agents import cv_parser, fixtures, job_parser, planner, profile_builder, tracing
from ..config import ROOT, get_settings
from ..models import Answer, Call, Candidate, Decision, EnrichedProfileRow, InterviewPlanRow, Job
from ..schemas.cv import CVProfile
from ..schemas.job import JobParsed
from ..schemas.plan import InterviewPlan
from ..schemas.voice import TranscriptTurn
from .activity import record_event
from .pdf import bytes_to_text
from .status import MAX_RETRIES, Status, check_transition

log = logging.getLogger(__name__)
settings = get_settings()
UPLOADS = ROOT / "data" / "uploads"


def _touch(c: Candidate, status: Status) -> None:
    c.status = check_transition(c.status, status).value
    c.updated_at = datetime.now(timezone.utc)


def _unique_slug(session: Session, cand: Candidate, name: str) -> str:
    base = fixtures.slugify(name) or f"cand_{cand.id}"
    taken = session.exec(select(Candidate).where(Candidate.slug == base)).first()
    if taken and taken.id != cand.id:
        return f"{base}_{cand.id}"
    return base


# ---------- jobs ----------

@tracing.observe(name="create_job")
def _parse_job(text: str) -> tuple[JobParsed, str | None]:
    parsed = job_parser.parse_job(text)
    return parsed, tracing.current_trace_url()


def create_job(session: Session, text: str, source_url: str | None = None) -> Job:
    with tracing.trace_attributes(trace_name="job_parsing", tags=["job"]):
        parsed, url = _parse_job(text)
    job = Job(title=parsed.title, company=parsed.company or settings.company_name, raw_text=text,
              source_url=source_url, parsed_json=parsed.model_dump(), langfuse_trace_url=url)
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


# ---------- candidates ----------

@tracing.observe(name="candidate_intake")
def _intake(cv_text: str, job: JobParsed, company: str) -> tuple[CVProfile, InterviewPlan, str | None]:
    cv = cv_parser.parse_cv(cv_text)
    plan = planner.plan_interview(job, cv, company)
    return cv, plan, tracing.current_trace_url()


def _display_path(pdf_path: str | None) -> str:
    if not pdf_path:
        return "<path>"
    path = Path(pdf_path)
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def preprocessing_hint(cand: Candidate) -> str | None:
    """Why this NEW candidate cannot be analysed automatically, or None."""
    if cand.status != Status.NEW.value:
        return None
    if not (cand.cv_text or "").strip():
        if cand.terminal_status == "INCOMPLETE" or not cand.cv_pdf_path:
            return None
        return f"Needs preprocessing (PDF without text): python -m tools.agent_task cv {_display_path(cand.cv_pdf_path)}"
    key = fixtures.key_for_text("cv", cand.cv_text or "")
    if not key:
        return None  # the rule-based analysis handles it
    slug = key
    data = fixtures.load("cv", key)
    if isinstance(data, dict):
        name = (data.get("candidate") or {}).get("full_name") or ""
        if name:
            slug = fixtures.slugify(name)
    if fixtures.load("plan", slug) is None:
        return f"Needs preprocessing: python -m tools.agent_task plan {slug}"
    return None


def _save_plan(session: Session, cand: Candidate, cv: CVProfile, plan: InterviewPlan, url: str | None) -> Candidate:
    cand.cv_json = cv.model_dump()
    cand.name = cv.candidate.full_name
    cand.email = cv.candidate.email
    cand.phone = cv.candidate.phone
    cand.slug = _unique_slug(session, cand, cv.candidate.full_name)
    cand.langfuse_trace_url = url
    if cand.terminal_status in {"INCOMPLETE", "ON_HOLD"}:
        cand.terminal_status = None
    session.add(InterviewPlanRow(candidate_id=cand.id, plan_json=plan.model_dump(), langfuse_trace_url=url))
    record_event(session, cand.id, "plan.published", {"questionCount": len(plan.questions)},
                 actor_type="system", actor_id="planner")
    _touch(cand, Status.PLANNED)
    session.add(cand)
    session.commit()
    session.refresh(cand)
    return cand


def add_candidate(session: Session, job_id: int, pdf_bytes: bytes, filename: str) -> Candidate:
    """Save the PDF. Parse and plan only when a precomputed CV fixture exists.

    An unknown CV stays NEW. The upload response includes preprocessing_hint.
    """
    job = session.get(Job, job_id)
    if not job:
        raise ValueError("job not found")
    cand = Candidate(job_id=job_id, source="CV upload", cv_file_name=Path(filename).name)
    session.add(cand)
    session.commit()
    session.refresh(cand)

    path = UPLOADS / f"cand{cand.id}_{Path(filename).name}"
    path.write_bytes(pdf_bytes)
    cand.cv_pdf_path = str(path)
    cand.cv_text = bytes_to_text(pdf_bytes)
    cand.slug = _unique_slug(session, cand, f"cand {cand.id}")
    session.add(cand)
    session.commit()

    if not (cand.cv_text or "").strip():
        # Scan without a text layer: stays NEW, Grok Build has to read it.
        record_event(session, cand.id, "case.created", {"jobId": str(job_id)},
                     actor_type="system", actor_id="intake")
        session.add(cand)
        session.commit()
        session.refresh(cand)
        return cand

    record_event(session, cand.id, "case.created", {"jobId": str(job_id)},
                 actor_type="system", actor_id="intake")
    session.add(cand)
    session.commit()
    with tracing.trace_attributes(session_id=f"candidate-{cand.id}", trace_name="candidate_intake",
                                  tags=["intake"], metadata={"job_id": job_id}):
        cv, plan, url = _intake(cand.cv_text, JobParsed.model_validate(job.parsed_json), job.company)
    return _save_plan(session, cand, cv, plan, url)


def reload_candidate(session: Session, candidate_id: int) -> Candidate:
    """Re-read fixtures, create the plan, and move NEW to PLANNED."""
    cand = session.get(Candidate, candidate_id)
    if not cand:
        raise ValueError("candidate not found")
    if cand.status != Status.NEW.value:
        raise ValueError(f"reload applies to status NEW, candidate is {cand.status}")
    job = session.get(Job, cand.job_id)
    if not job:
        raise ValueError("job not found")
    hint = preprocessing_hint(cand)
    if hint:
        raise ValueError(hint)
    try:
        with tracing.trace_attributes(session_id=f"candidate-{cand.id}", trace_name="candidate_reload",
                                      tags=["intake"], metadata={"job_id": cand.job_id}):
            cv, plan, url = _intake(cand.cv_text, JobParsed.model_validate(job.parsed_json), job.company)
    except (RuntimeError, ValidationError) as e:
        raise ValueError(str(e)) from e
    return _save_plan(session, cand, cv, plan, url)


DOCS_REQUEST_SUBJECT = "Ihre Bewerbung - Lebenslauf fehlt"


def analyze_pending(session: Session) -> dict:
    """The intake agent: analyse every waiting application, prepare a document request for incomplete ones.

    NEW with a CV text -> CV analysis + planned questions (precomputed by Grok Build if available, else rules).
    INCOMPLETE (no CV) -> one prepared email asking for the CV (stub, HR sends it). Nothing is decided.
    """
    from ..models import CommMessageRow

    analysed, requested, failed = [], [], []
    for cand in session.exec(select(Candidate).where(Candidate.status == Status.NEW.value)).all():
        if cand.terminal_status == "INCOMPLETE" or not (cand.cv_text or "").strip():
            if cand.terminal_status != "INCOMPLETE":
                continue
            has_request = session.exec(select(CommMessageRow).where(
                CommMessageRow.candidate_id == cand.id, CommMessageRow.template_id == "docs_request")).first()
            if has_request:
                continue
            job = session.get(Job, cand.job_id)
            title = job.title if job else ""
            body = (f"Guten Tag {cand.name},\n\nvielen Dank für Ihre Bewerbung als {title}. "
                    "Leider ist Ihr Lebenslauf bei uns nicht angekommen. Könnten Sie ihn uns als PDF nachreichen? "
                    "Danach melden wir uns mit ein paar kurzen Rückfragen.\n\n"
                    f"Mit freundlichen Grüßen\nHR-Team {settings.company_name}")
            session.add(CommMessageRow(candidate_id=cand.id, channel="email", template_id="docs_request",
                                       subject=DOCS_REQUEST_SUBJECT, body=body, status="draft"))
            record_event(session, cand.id, "communication.sent", {"templateId": "docs_request", "status": "draft"},
                         actor_type="agent", actor_id="intake-agent")
            session.commit()
            requested.append(cand.name)
            continue
        try:
            reload_candidate(session, cand.id)
            record_event(session, cand.id, "preprocessing.reloaded", {"by": "intake-agent"},
                         actor_type="agent", actor_id="intake-agent")
            session.commit()
            analysed.append(cand.name)
        except ValueError as exc:
            failed.append({"name": cand.name, "reason": str(exc)})
    return {"analysed": analysed, "documentsRequested": requested, "failed": failed}


def replan(session: Session, candidate_id: int) -> InterviewPlanRow:
    cand = session.get(Candidate, candidate_id)
    job = session.get(Job, cand.job_id)
    with tracing.trace_attributes(session_id=f"candidate-{cand.id}", trace_name="replan", tags=["planner"]):
        plan = planner.plan_interview(JobParsed.model_validate(job.parsed_json),
                                      CVProfile.model_validate(cand.cv_json), job.company)
    row = InterviewPlanRow(candidate_id=cand.id, plan_json=plan.model_dump())
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def latest_plan(session: Session, candidate_id: int) -> InterviewPlanRow | None:
    return session.exec(select(InterviewPlanRow).where(InterviewPlanRow.candidate_id == candidate_id)
                        .order_by(InterviewPlanRow.id.desc())).first()


# ---------- calls ----------

def call_blocker(cand: Candidate, plan: InterviewPlanRow | None) -> str | None:
    """Why no call may be placed yet, or None. The agent only calls with a CV analysis and concrete questions."""
    if not cand.cv_json or not (cand.cv_json.get("experience") or cand.cv_json.get("education")):
        return "not ready: no CV analysis yet"
    if not plan:
        return "candidate has no plan"
    if not (plan.plan_json or {}).get("questions"):
        return "not ready: the plan has no clarification questions"
    return None


def create_call(session: Session, candidate_id: int) -> Call:
    cand = session.get(Candidate, candidate_id)
    plan = latest_plan(session, candidate_id)
    blocker = call_blocker(cand, plan)
    if blocker:
        raise ValueError(blocker)
    if cand.status == Status.NO_ANSWER and cand.retry_count >= MAX_RETRIES:
        raise ValueError("maximum number of call attempts reached")
    if cand.terminal_status in {"ON_HOLD", "INCOMPLETE"}:
        cand.terminal_status = None
    _touch(cand, Status.CALL_SENT)
    call = Call(candidate_id=cand.id, plan_id=plan.id, token=secrets.token_urlsafe(16),
                provider=settings.voice_provider)
    session.add(call)
    session.flush()
    record_event(session, cand.id, "call.session_created", {"callId": str(call.id)},
                 actor_type="human", actor_id="HR")
    session.add(cand)
    session.commit()
    session.refresh(call)
    return call


def call_link(call: Call) -> str:
    return f"{settings.public_base_url}/call/{call.token}"


def mark_no_answer(session: Session, candidate_id: int) -> Candidate:
    cand = session.get(Candidate, candidate_id)
    _touch(cand, Status.NO_ANSWER)
    cand.retry_count += 1
    session.add(cand)
    session.commit()
    return cand


def call_started(session: Session, call: Call) -> None:
    cand = session.get(Candidate, call.candidate_id)
    _touch(cand, Status.IN_CALL)
    call.status = "IN_PROGRESS"
    call.started_at = datetime.now(timezone.utc)
    record_event(session, cand.id, "call.started", {"callId": str(call.id)},
                 actor_type="agent", actor_id="call")
    session.add_all([cand, call])
    session.commit()


def call_ended(session: Session, call: Call, transcript: list[TranscriptTurn], reason: str,
               trace_url: str | None = None) -> None:
    cand = session.get(Candidate, call.candidate_id)
    call.status = "ENDED"
    call.ended_at = datetime.now(timezone.utc)
    if call.started_at:
        started = call.started_at if call.started_at.tzinfo else call.started_at.replace(tzinfo=timezone.utc)
        call.duration_s = (call.ended_at - started).total_seconds()
    call.transcript_json = [t.model_dump() for t in transcript]
    call.end_reason = reason
    call.langfuse_trace_url = trace_url or call.langfuse_trace_url
    candidate_spoke = any(t.speaker == "candidate" for t in transcript)
    if reason == "no_consent":
        # No interview took place and no profile will be built. HR sees the case on hold, not as a running call.
        _touch(cand, Status.CALL_SENT)
        cand.terminal_status = "ON_HOLD"
        record_event(session, cand.id, "call.consent_declined", {"callId": str(call.id)},
                     actor_type="agent", actor_id="call")
    elif not candidate_spoke:
        _touch(cand, Status.CALL_SENT)  # nothing happened, link stays valid for a retry
    else:
        _touch(cand, Status.COMPLETED)
    record_event(session, cand.id, "call.ended", {"callId": str(call.id), "reason": reason},
                 actor_type="agent", actor_id="call")
    session.add_all([cand, call])
    session.commit()


# ---------- profile ----------

@tracing.observe(name="profile_building")
def _build(job, cv, plan, answers, transcript, call_date, language_checked=True):
    profile, report = profile_builder.build_profile(
        job, cv, plan, answers, transcript, call_date, language_checked=language_checked)
    return profile, report, tracing.current_trace_url()


def build_profile_for_call(session: Session, call_id: int) -> EnrichedProfileRow:
    call = session.get(Call, call_id)
    cand = session.get(Candidate, call.candidate_id)
    job = session.get(Job, cand.job_id)
    plan = session.get(InterviewPlanRow, call.plan_id)
    rows = session.exec(select(Answer).where(Answer.call_id == call_id)).all()
    answers = [{"question_id": a.question_id, "summary": a.summary, "quote": a.quote, "language": a.language,
                "kind": a.kind, "extra_json": a.extra_json}
               for a in rows]
    transcript = [TranscriptTurn(**t) for t in (call.transcript_json or [])]
    with tracing.trace_attributes(session_id=f"candidate-{cand.id}", trace_name="profile_building",
                                  tags=["profile"], metadata={"call_id": call_id}):
        profile, report, url = _build(JobParsed.model_validate(job.parsed_json), CVProfile.model_validate(cand.cv_json),
                                      InterviewPlan.model_validate(plan.plan_json), answers, transcript,
                                      (call.ended_at or datetime.now(timezone.utc)).date(),
                                      language_checked=call.provider != "mazed")
    row = EnrichedProfileRow(candidate_id=cand.id, call_id=call_id, profile_json=profile.model_dump(),
                             guardrail_report=report, langfuse_trace_url=url)
    _touch(cand, Status.PROFILE_READY)
    session.add(row)
    session.flush()
    record_event(session, cand.id, "profile.published",
                 {"callId": str(call_id), "profileId": str(row.id)},
                 actor_type="agent", actor_id="profile")
    session.add(cand)
    session.commit()
    session.refresh(row)
    tracing.flush()
    return row


def latest_profile(session: Session, candidate_id: int) -> EnrichedProfileRow | None:
    return session.exec(select(EnrichedProfileRow).where(EnrichedProfileRow.candidate_id == candidate_id)
                        .order_by(EnrichedProfileRow.id.desc())).first()


# ---------- HR ----------

def decide(session: Session, candidate_id: int, action: str, note: str | None = None) -> Decision:
    if action not in {"invite", "reject"}:
        raise ValueError("action must be invite or reject")
    cand = session.get(Candidate, candidate_id)
    _touch(cand, Status.HR_DECIDED)
    cand.terminal_status = "INVITED" if action == "invite" else "REJECTED"
    d = Decision(candidate_id=candidate_id, action=action, note=note)
    record_event(session, candidate_id, "decision.recorded", {"decision": action},
                 actor_type="human", actor_id="HR")
    session.add_all([d, cand])
    session.commit()
    session.refresh(d)
    return d


def fact_flags(cand: Candidate, profile: dict | None) -> dict:
    """Fact-based fields for dashboard filters. No scores."""
    cv = cand.cv_json or {}
    flags = {
        "earliest_start_date": None,
        "german_segment_in_call": False,
        "has_cv_differences": False,
        "cv_german_level": next((l.get("stated_level") for l in cv.get("languages", []) if l.get("language") == "de"),
                                None),
        "cv_gaps": len(cv.get("gaps", [])),
    }
    if profile:
        lg = profile.get("logistics", {})
        seg = lg.get("language_segment") or {}
        flags["earliest_start_date"] = lg.get("earliest_start_date")
        flags["german_segment_in_call"] = bool(seg.get("took_place") and seg.get("language") == "de")
        flags["has_cv_differences"] = bool(profile.get("differences_from_cv"))
    return flags
