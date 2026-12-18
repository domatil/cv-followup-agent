"""Load the fictional demo desk: 2 extra jobs and the people in seed/demo_people.py.

Everything is built from the specs with our own code: CV profile with computed gaps,
call plan, a short transcript, saved answers and the profile from the rule-based
profile builder (quotes verified against the transcript). No LLM API is called.
"""
from __future__ import annotations

import secrets
import zlib
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session

from backend.app.agents import guardrails, profile_builder
from backend.app.agents.planner import CLOSING, CONSENT, opening_line
from backend.app.config import ROOT
from backend.app.models import (ActivityEventRow, Answer, Call, Candidate, CommMessageRow, Decision,
                                EnrichedProfileRow, InternalNoteRow, InterviewPlanRow, InterviewRoundRow, Job,
                                OfferRow)
from backend.app.schemas.cv import CVExtraction, CVProfile
from backend.app.schemas.job import JobParsed
from backend.app.schemas.plan import InterviewPlan
from backend.app.schemas.voice import TranscriptTurn
from backend.app.services.dates import find_gaps

from .demo_jobs import BACKEND, FRONTEND
from .demo_people import PEOPLE

TODAY = date(2026, 12, 18)
NOW = datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc)
UPLOADS = ROOT / "data" / "uploads" / "demo"
HR = "hr.demo"

KEYWORDS = {
    "mkt": {"R3": ["marketing", "operations", "coordinator", "community", "event"], "R4": ["excel", "sheets"],
            "R5": ["social", "instagram", "meta", "linkedin"], "R6": ["python", "sql"],
            "R7": ["crm", "hubspot", "brevo"]},
    "be": {"R1": ["python"], "R2": ["rest", "api", "fastapi", "django"], "R3": ["sql", "postgres", "mysql", "oracle"],
           "R5": ["webrtc", "livekit", "websocket"], "R6": ["ats", "recruiting", "hr tool"]},
    "fe": {"R1": ["react"], "R2": ["typescript"], "R3": ["wcag", "accessib"],
           "R5": ["design system", "storybook", "component"], "R6": ["next.js"]},
}
CALLED = {"PROFILE_READY", "INVITED", "REJECTED", "POOLED", "INTERVIEW_SCHEDULED", "INTERVIEW_DONE",
          "OFFER_DRAFT", "OFFER_SENT", "OFFER_ACCEPTED", "OFFER_DECLINED", "HIRED", "WITHDRAWN"}
DECISION = {"INVITED": "invite", "REJECTED": "reject", "POOLED": "pool"}
LEVELS = ["a1", "a2", "b1", "b2", "c1", "c2", "native"]


def _dt(day: date, hour: int = 9, minute: int = 0) -> datetime:
    day = min(day, TODAY)
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=timezone.utc)


def _slug(name: str) -> str:
    import unicodedata
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return "-".join(plain.lower().replace("-", " ").split())


def _event(s: Session, cid: int, at: datetime, kind: str, actor_type: str, actor_id: str, **payload) -> None:
    s.add(ActivityEventRow(candidate_id=cid, occurred_at=at, actor_type=actor_type, actor_id=actor_id,
                           event_type=kind, payload=payload))


# ---------- jobs ----------

def create_jobs(s: Session) -> dict[str, Job]:
    jobs = {}
    for key, spec in (("be", BACKEND), ("fe", FRONTEND)):
        parsed = JobParsed.model_validate(spec)
        job = Job(title=parsed.title, company=parsed.company, raw_text=f"{parsed.title}\n\n{parsed.summary}",
                  parsed_json=parsed.model_dump(), created_at=datetime(2026, 10, 20, 9, tzinfo=timezone.utc))
        s.add(job)
        s.flush()
        jobs[key] = job
    return jobs


# ---------- CV ----------

def build_cv(p: dict) -> CVProfile:
    slug = _slug(p["n"])
    ext = CVExtraction.model_validate({
        "candidate": {"full_name": p["n"], "email": f"{slug.replace('-', '.')}@example.com",
                      "phone": f"+43 1 555 {zlib.crc32(slug.encode()) % 9000 + 1000}", "location": "Vienna"},
        "experience": [{"id": f"E{i}", "company": c, "role": r, "start": a, "end": b, "description": d,
                        "skills_mentioned": sk} for i, (c, r, a, b, d, sk) in enumerate(p.get("ex", []), 1)],
        "education": [{"id": f"ED{i}", "institution": inst, "degree": deg, "field": f, "start": a, "end": b}
                      for i, (inst, deg, f, a, b) in enumerate(p.get("ed", []), 1)],
        "skills": [{"name": n, "context": c, "experience_ids": ids} for n, c, ids in p.get("sk", [])],
        "languages": [{"language": l, "stated_level": lv} for l, lv in p.get("lg", [])],
        "certifications": [],
        "vague_claims": [{"id": f"V{i}", "text": t, "why_unclear": w} for i, (t, w, _q, _a) in enumerate(p.get("v", []), 1)],
        "inconsistencies": [{"id": f"I{i}", "description": d, "refs": refs}
                            for i, (d, refs, *_rest) in enumerate(p.get("i", []), 1)],
    })
    return CVProfile(**ext.model_dump(), gaps=find_gaps(ext, today=TODAY))


def cv_markdown(cv: CVProfile) -> str:
    c = cv.candidate
    lines = [f"# {c.full_name}", "", f"{c.location} · {c.email} · {c.phone}", "", "## Experience", ""]
    for e in cv.experience:
        lines += [f"**{e.role}**, {e.company} ({e.start} to {e.end})", "", e.description, ""]
    lines += ["## Education", ""]
    for ed in cv.education:
        lines += [f"- {ed.degree} {ed.field or ''}, {ed.institution} ({ed.start} to {ed.end})"]
    lines += ["", "## Skills", ""] + [f"- {sk.name}" + (f": {sk.context}" if sk.context else "") for sk in cv.skills]
    lines += ["", "## Languages", ""] + [f"- {l.language}: {l.stated_level}" for l in cv.languages]
    return "\n".join(lines) + "\n"


def write_pdf(slug: str, md: str) -> str | None:
    try:
        from .make_pdfs import render
        UPLOADS.mkdir(parents=True, exist_ok=True)
        path = UPLOADS / f"{slug}.md"
        path.write_text(md, encoding="utf-8")
        return str(render(path))
    except Exception as exc:  # PDF is a nice to have for the demo
        print(f"    (no PDF for {slug}: {exc})")
        return None


# ---------- plan ----------

def _lang_ok(cv: CVProfile, lang: str, level: str | None) -> bool:
    want = LEVELS.index(level.lower()) if level and level.lower() in LEVELS else 3
    for l in cv.languages:
        if l.language == lang and (l.stated_level or "").lower() in LEVELS:
            return LEVELS.index(l.stated_level.lower()) >= want
    return False


def _coverage(job: JobParsed, cv: CVProfile, key: str, p: dict) -> list[dict]:
    rows = []
    u = p.get("u", {})
    for req in job.requirements:
        if req.id in u:
            status = u[req.id][2]
            rows.append({"requirement_id": req.id, "cv_status": status, "cv_evidence": None,
                         "note": "Not stated in the CV." if status == "missing" else "Mentioned without detail."})
            continue
        if req.category == "language":
            lang = "de" if "german" in req.text.lower() else "en"
            level = next((w for w in req.text.replace(",", " ").split() if w.lower() in LEVELS), None)
            ok = _lang_ok(cv, lang, level)
            rows.append({"requirement_id": req.id, "cv_status": "confirmed" if ok else "unclear",
                         "cv_evidence": "Languages section" if ok else None,
                         "note": "Level stated in the CV." if ok else "Stated level is below or not given."})
            continue
        if req.category == "education":
            ok = any(ed.degree in {"BA", "BSc", "MSc", "MA"} for ed in cv.education)
            rows.append({"requirement_id": req.id, "cv_status": "confirmed" if ok else "missing",
                         "cv_evidence": "Education section" if ok else None,
                         "note": "Degree listed." if ok else "No degree listed."})
            continue
        words = KEYWORDS[key].get(req.id, [req.text.lower()])
        exp_hit = next((e.id for e in cv.experience
                        if any(w in (e.description + " " + e.role + " " + " ".join(e.skills_mentioned)).lower()
                               for w in words)), None)
        skill_hit = any(any(w in sk.name.lower() for w in words) for sk in cv.skills)
        if exp_hit:
            rows.append({"requirement_id": req.id, "cv_status": "confirmed", "cv_evidence": f"Experience {exp_hit}",
                         "note": "Shown in the listed experience."})
        elif skill_hit:
            rows.append({"requirement_id": req.id, "cv_status": "unclear", "cv_evidence": "Skills section",
                         "note": "Listed as a skill without context."})
        else:
            rows.append({"requirement_id": req.id, "cv_status": "missing", "cv_evidence": None,
                         "note": "Not stated in the CV."})
    return rows


def _req_for(text: str, key: str) -> str | None:
    low = text.lower()
    for rid, words in KEYWORDS[key].items():
        if any(w in low for w in words):
            return rid
    return None


def build_plan(job: Job, cv: CVProfile, key: str, p: dict) -> tuple[InterviewPlan, dict[str, str]]:
    """Return the plan and the planned answer per question id ('' when not asked yet)."""
    parsed = JobParsed.model_validate(job.parsed_json)
    questions, answers = [], {}

    def add(qid, rid, source, ref, text, answer, seconds, lang="en"):
        questions.append({"id": qid, "requirement_id": rid, "source": source, "source_ref": ref, "question": text,
                          "follow_up_if": None, "follow_up": None, "max_seconds": seconds, "language": lang})
        answers[qid] = answer

    n = 0
    for gap in cv.gaps[:1]:
        n += 1
        add(f"Q{n}", None, "gap", gap.id,
            f"Your CV shows a gap between {gap.start} and {gap.end}. What were you doing during that time?",
            p.get("g", ""), 50)
    for i, (_d, _refs, rid, q, a, _says, _said) in enumerate(p.get("i", []), 1):
        n += 1
        add(f"Q{n}", rid, "inconsistency", f"I{i}", q, a, 40)
    for i, (text, _w, q, a) in enumerate(p.get("v", []), 1):
        n += 1
        add(f"Q{n}", _req_for(text + " " + q, key), "vague_claim", f"V{i}", q, a, 40)
    for rid, (q, a, _status) in p.get("u", {}).items():
        n += 1
        add(f"Q{n}", rid, "requirement", None, q, a, 35)
    language_check = None
    if p.get("de"):
        q, a, rid = p["de"]
        n += 1
        add(f"Q{n}", rid, "requirement", None, q, a, 35, "de")
        language_check = {"language": "de", "requirement_id": rid, "switch_before_question_id": f"Q{n}",
                          "transition_line": "Lassen Sie uns für eine Frage kurz auf Deutsch weitermachen."}
    log = parsed.logistics
    start_text = f"The role starts in {log.start_date}. When could you start?"
    fmt_text = f"The role is {log.hours_per_week:g} hours per week, hybrid, with office days at Praterstern. Does that work for you?"
    plan = InterviewPlan(
        requirement_coverage=_coverage(parsed, cv, key, p), questions=questions, language_check=language_check,
        logistics_questions=[{"id": "L1", "topic": "start_date", "question": start_text},
                             {"id": "L2", "topic": "work_format", "question": fmt_text}],
        opening=opening_line(job.company), consent_question=CONSENT, closing=CLOSING)
    answers["L1"] = (p.get("start") or ("", None))[0]
    answers["L2"] = p.get("fmt", "")
    return guardrails.filter_plan(plan), answers


# ---------- call ----------

def run_call(plan: InterviewPlan, answers: dict[str, str], p: dict):
    turns, rows = [], []

    def say(speaker, text, lang="en"):
        turns.append(TranscriptTurn(turn_id=f"T{len(turns) + 1}", speaker=speaker, text=text, lang=lang,
                                    t_start=len(turns) * 14.0, t_end=len(turns) * 14.0 + 12.0))

    say("agent", plan.opening + " " + plan.consent_question)
    say("candidate", "Yes, that's fine.")
    switch = plan.language_check.switch_before_question_id if plan.language_check else None
    for q in plan.questions:
        if q.id == switch:
            say("agent", plan.language_check.transition_line, "de")
        say("agent", q.question, q.language)
        a = answers.get(q.id) or ""
        if not a:
            continue
        say("candidate", a, q.language)
        rows.append({"question_id": q.id, "summary": a, "quote": a, "language": q.language, "kind": "answer",
                     "extra_json": None})
        if q.id == switch:
            say("agent", "Danke. Let's continue in English.")
    for i, (_d, _refs, rid, _q, a, says, said) in enumerate(p.get("i", []), 1):
        rows.append({"question_id": rid or f"I{i}", "summary": said, "quote": a, "language": "en",
                     "kind": "cv_difference",
                     "extra_json": {"requirement_id": rid, "topic": f"I{i}", "cv_says": says, "candidate_said": said,
                                    "quote": a}})
    for lq in plan.logistics_questions:
        say("agent", lq.question)
        a = answers.get(lq.id) or ""
        if a:
            say("candidate", a)
            rows.append({"question_id": lq.id, "summary": a, "quote": a, "language": "en", "kind": "answer",
                         "extra_json": None})
    start_text, start_date = p.get("start") or (None, None)
    rows.append({"question_id": "L1", "summary": start_text or "", "quote": None, "language": "en", "kind": "logistics",
                 "extra_json": {"earliest_start_text": start_text, "earliest_start_date": start_date,
                                "hours_per_week": p.get("hrs"), "work_format_note": p.get("fmt")}})
    say("agent", plan.closing)
    return turns, rows


# ---------- people ----------

def load_person(s: Session, p: dict, jobs: dict[str, Job]) -> Candidate:
    job = jobs[p["j"]]
    stage = p["st"]
    applied = date.fromisoformat(p["ap"])
    slug = _slug(p["n"])
    cand = Candidate(job_id=job.id, name=p["n"], email=f"{slug.replace('-', '.')}@example.com",
                     phone=f"+43 1 555 {zlib.crc32(slug.encode()) % 9000 + 1000}", source=p.get("src", "Direct apply"),
                     slug=slug, assignee_id=HR, cv_file_name=f"{slug}.pdf", status="NEW",
                     created_at=_dt(applied, 9), updated_at=_dt(applied, 9))
    s.add(cand)
    s.flush()
    _event(s, cand.id, _dt(applied, 9), "application.intake", "human", HR, source=cand.source)
    if stage in {"NEW", "INCOMPLETE"} or not p.get("ex"):
        if stage == "INCOMPLETE":
            cand.terminal_status = "INCOMPLETE"
            cand.cv_file_name = None
        elif p.get("ex"):
            # CV received as PDF, analysis by Grok Build still pending (no cv_json, no plan yet).
            md = cv_markdown(build_cv(p))
            cand.cv_text = md
            cand.cv_pdf_path = write_pdf(slug, md)
        s.add(cand)
        return cand

    cv = build_cv(p)
    cand.cv_json = cv.model_dump()
    md = cv_markdown(cv)
    cand.cv_text = md
    cand.cv_pdf_path = write_pdf(slug, md)
    plan, answers = build_plan(job, cv, p["j"], p)
    plan_day = applied + timedelta(days=1)
    plan_row = InterviewPlanRow(candidate_id=cand.id, plan_json=plan.model_dump(), created_at=_dt(plan_day, 8))
    s.add(plan_row)
    s.flush()
    _event(s, cand.id, _dt(plan_day, 8), "plan.published", "system", "planner", questionCount=len(plan.questions))
    cand.status = "PLANNED"
    cand.updated_at = _dt(plan_day, 8)
    if stage == "ON_HOLD":
        cand.terminal_status = "ON_HOLD"
    if stage in {"PLANNED", "ON_HOLD"}:
        s.add(cand)
        return cand

    call_day = applied + timedelta(days=2)
    call = Call(candidate_id=cand.id, plan_id=plan_row.id, token=secrets.token_urlsafe(16), provider="text",
                created_at=_dt(call_day, 8))
    s.add(call)
    s.flush()
    _event(s, cand.id, _dt(call_day, 8), "call.session_created", "human", HR, callId=str(call.id))
    if stage == "CALL_READY":
        cand.status = "CALL_SENT"
        cand.updated_at = _dt(call_day, 8)
        s.add(cand)
        return cand

    turns, rows = run_call(plan, answers, p)
    call.status, call.end_reason = "ENDED", "completed"
    call.started_at, call.ended_at = _dt(call_day, 10), _dt(call_day, 10, 5)
    call.duration_s = turns[-1].t_end
    call.transcript_json = [t.model_dump() for t in turns]
    for r in rows:
        s.add(Answer(call_id=call.id, question_id=r["question_id"], kind=r["kind"], summary=r["summary"],
                     quote=r["quote"], language=r["language"], extra_json=r["extra_json"], created_at=call.ended_at))
    profile, report = profile_builder.build_profile(JobParsed.model_validate(job.parsed_json), cv, plan, rows, turns,
                                                    call_day, language_checked=True)
    s.add(EnrichedProfileRow(candidate_id=cand.id, call_id=call.id, profile_json=profile.model_dump(),
                             guardrail_report=report, created_at=_dt(call_day, 10, 6)))
    _event(s, cand.id, _dt(call_day, 10), "call.started", "agent", "call", callId=str(call.id))
    _event(s, cand.id, _dt(call_day, 10, 5), "call.ended", "agent", "call", callId=str(call.id), reason="completed")
    _event(s, cand.id, _dt(call_day, 10, 6), "profile.published", "agent", "profile", callId=str(call.id))
    cand.status = "PROFILE_READY"
    cand.updated_at = _dt(call_day, 10, 6)
    if stage == "PROFILE_READY":
        s.add(cand)
        return cand

    decide_day = call_day + timedelta(days=1)
    action = DECISION.get(stage, "invite")
    note, codes = p.get("dec", ("Decision recorded by HR.", []))
    s.add(Decision(candidate_id=cand.id, action=action, decided_by=HR, note=note, reason_codes=codes,
                   profile_version="1", override_open_points=bool(profile.open_points) and action == "invite",
                   override_reason="Open points to be covered in the interview." if profile.open_points and action == "invite" else None,
                   created_at=_dt(decide_day, 11)))
    _event(s, cand.id, _dt(decide_day, 11), "decision.recorded", "human", HR, decision=action, reasonCodes=codes)
    if action in {"invite", "reject"}:
        tpl = "invite_interview" if action == "invite" else "reject_screening"
        subject = ("Einladung zum Gespräch - " if action == "invite" else "Ihre Bewerbung - ") + job.title
        body = (f"Guten Tag {p['n']},\n\n" + (f"wir laden Sie zum Gespräch für {job.title} ein." if action == "invite"
                else "vielen Dank für Ihre Bewerbung. Wir gehen diesmal nicht weiter.") + "\n\nMit freundlichen Grüßen\nHR")
        s.add(CommMessageRow(candidate_id=cand.id, template_id=tpl, subject=subject, body=body, status="sent_stub",
                             created_at=_dt(decide_day, 11, 30), sent_at=_dt(decide_day, 11, 30)))
        _event(s, cand.id, _dt(decide_day, 11, 30), "communication.sent", "human", HR, templateId=tpl)
    if action == "pool":
        s.add(InternalNoteRow(candidate_id=cand.id, body=note, author_id=HR, created_at=_dt(decide_day, 11, 5)))
        _event(s, cand.id, _dt(decide_day, 11, 5), "note.added", "human", HR)
    cand.status = "HR_DECIDED"
    cand.terminal_status = stage
    cand.updated_at = _dt(decide_day, 11)

    iv = p.get("iv")
    if iv:
        s.add(InterviewRoundRow(candidate_id=cand.id, scheduled_at=iv["at"], location=iv["loc"],
                                interviewers=iv["who"], status=iv["status"], outcome=iv.get("outcome"),
                                notes=iv.get("notes"), updated_at=_dt(decide_day, 12)))
        _event(s, cand.id, _dt(decide_day, 12), "interview.scheduled", "human", HR, scheduledAt=iv["at"])
        if iv["status"] == "done":
            done = datetime.fromisoformat(iv["at"]).date()
            _event(s, cand.id, _dt(done, 16), "interview.completed", "human", HR, outcome=iv.get("outcome"))
    of = p.get("of")
    if of:
        done = datetime.fromisoformat(p["iv"]["at"]).date() + timedelta(days=2)
        s.add(OfferRow(candidate_id=cand.id, title=of["title"], salary_text=of["salary"], start_date=of["start"],
                       status=of["status"], updated_at=_dt(done, 10)))
        _event(s, cand.id, _dt(done, 10), "offer.updated", "human", HR, status=of["status"])
        if stage == "HIRED":
            _event(s, cand.id, _dt(done + timedelta(days=3), 10), "hire.completed", "human", HR, startDate=of["start"])
    if stage == "WITHDRAWN":
        _event(s, cand.id, _dt(decide_day + timedelta(days=2), 9), "case.status_changed", "human", HR,
               status="WITHDRAWN", reason="Candidate withdrew the application.")
    s.add(cand)
    return cand


def load(s: Session, marketing_job: Job) -> list[Candidate]:
    jobs = {"mkt": marketing_job, **create_jobs(s)}
    out = []
    for p in PEOPLE:
        if p["n"] == "Sofia Marin":  # already loaded from seed/cvs with her own plan
            continue
        out.append(load_person(s, p, jobs))
    s.commit()
    return out


def check_texts() -> list[str]:
    """Guardrail scan over every text in the specs."""
    hits = []

    def walk(value, where):
        if isinstance(value, str):
            for h in guardrails.protected_topic_hits(value):
                hits.append(f"{where}: protected topic '{h}' in {value[:60]!r}")
        elif isinstance(value, dict):
            for k, v in value.items():
                walk(v, f"{where}.{k}")
        elif isinstance(value, (list, tuple)):
            for i, v in enumerate(value):
                walk(v, f"{where}[{i}]")
    for p in PEOPLE:
        walk(p, p["n"])
    return hits
