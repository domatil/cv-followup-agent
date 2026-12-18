"""Map our rows onto the terminal UI contract (camelCase, no scores)."""
from datetime import datetime, timezone

from sqlmodel import Session, select

from ..agents.fixtures import slugify
from ..config import get_settings
from ..models import Answer, Call, Candidate, Decision, EnrichedProfileRow, InterviewPlanRow, Job, OfferRow
from .pipeline import latest_plan, latest_profile, preprocessing_hint

_DOWNSTREAM = {
    "INVITED", "REJECTED", "POOLED",
    "INTERVIEW_SCHEDULED", "INTERVIEW_DONE",
    "OFFER_DRAFT", "OFFER_SENT", "OFFER_ACCEPTED", "OFFER_DECLINED",
    "HIRED", "WITHDRAWN",
}
_DECISION_STATUS = {"invite": "INVITED", "reject": "REJECTED", "pool": "POOLED"}
_COVERAGE = {"confirmed": "in CV", "unclear": "unclear", "missing": "not in CV"}
_QUESTION_SOURCES = {"requirement", "gap", "vague_claim", "inconsistency", "logistics", "language_check"}


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def find_candidate(session: Session, key: str) -> Candidate | None:
    key = (key or "").strip()
    if not key:
        return None
    if key.isdigit():
        row = session.get(Candidate, int(key))
        if row:
            return row
    row = session.exec(select(Candidate).where(Candidate.slug == key)).first()
    if row:
        return row
    for cand in session.exec(select(Candidate)).all():
        if cand.name and slugify(cand.name) == key:
            return cand
    return None


def latest_decision(session: Session, candidate_id: int) -> Decision | None:
    return session.exec(
        select(Decision).where(Decision.candidate_id == candidate_id).order_by(Decision.id.desc())
    ).first()


def latest_call(session: Session, candidate_id: int) -> Call | None:
    return session.exec(
        select(Call).where(Call.candidate_id == candidate_id).order_by(Call.id.desc())
    ).first()


def public_status(cand: Candidate, has_profile: bool, decision: Decision | None) -> str:
    extra = cand.terminal_status
    if cand.status == "NEW" and extra == "INCOMPLETE":
        return "INCOMPLETE"
    if extra == "ON_HOLD" and cand.status in {"NEW", "PLANNED", "CALL_SENT", "NO_ANSWER"}:
        return "ON_HOLD"
    if cand.status == "HR_DECIDED":
        if extra in _DOWNSTREAM:
            return extra
        if decision and decision.action in _DECISION_STATUS:
            return _DECISION_STATUS[decision.action]
        return "INVITED"
    if cand.status == "COMPLETED":
        return "PROFILE_READY" if has_profile else "IN_CALL"
    return {
        "NEW": "NEW",
        "PLANNED": "PLANNED",
        "CALL_SENT": "CALL_READY",
        "IN_CALL": "IN_CALL",
        "NO_ANSWER": "CALL_READY",
        "PROFILE_READY": "PROFILE_READY",
    }.get(cand.status, "NEW")


def _language(text: str, explicit: str | None) -> str:
    if explicit in {"de", "en"}:
        return explicit
    if any(ch in (text or "") for ch in "äöüÄÖÜß"):
        return "de"
    return "en"


def plan_questions(plan: dict | None) -> list[dict]:
    if not plan:
        return []
    out: list[dict] = []
    language_check = plan.get("language_check")
    switch_at = language_check.get("switch_before_question_id") if language_check else None
    inserted = False
    for question in plan.get("questions") or []:
        if language_check and question.get("id") == switch_at and not inserted:
            out.append(_language_check_question(language_check))
            inserted = True
        source = question.get("source")
        if source not in _QUESTION_SOURCES:
            source = "requirement"
        out.append({
            "id": question.get("id"),
            "text": question.get("question") or "",
            "language": _language(question.get("question") or "", question.get("language")),
            "source": source,
            "requirementId": question.get("requirement_id"),
            "maxSeconds": int(question.get("max_seconds") or 30),
        })
    if language_check and not inserted:
        out.append(_language_check_question(language_check))
    for item in plan.get("logistics_questions") or []:
        text = item.get("question") or ""
        out.append({
            "id": item.get("id"),
            "text": text,
            "language": _language(text, None),
            "source": "logistics",
            "requirementId": None,
            "maxSeconds": 30,
        })
    return out


def _language_check_question(check: dict) -> dict:
    text = check.get("transition_line") or ""
    lang = check.get("language") if check.get("language") in {"de", "en"} else "de"
    return {
        "id": f"LC-{lang}",
        "text": text,
        "language": lang,
        "source": "language_check",
        "requirementId": check.get("requirement_id"),
        "maxSeconds": 20,
    }


def requirement_coverage(plan: dict | None) -> list[dict]:
    if not plan:
        return []
    rows = []
    for row in plan.get("requirement_coverage") or []:
        status = row.get("cv_status") or "unclear"
        rows.append({
            "requirementId": row.get("requirement_id"),
            "cvStatus": status,
            "coverage": _COVERAGE.get(status, "unclear"),
            "note": row.get("note") or "",
        })
    return rows


def _quotes(raw: list | None, transcript: list) -> list[dict]:
    quotes = []
    for quote in raw or []:
        text = quote.get("text") or ""
        turn = quote.get("turn_id") or _turn_for(text, transcript)
        if not text:
            continue
        quotes.append({"text": text, "turnId": turn or "", "source": "call"})
    return quotes


def _turn_for(quote: str | None, transcript: list) -> str | None:
    needle = (quote or "").strip().lower()
    if not needle:
        return None
    for turn in transcript:
        if turn.get("speaker") != "candidate":
            continue
        if needle in (turn.get("text") or "").lower():
            return turn.get("turn_id")
    return None


def map_profile(profile: dict, plan: dict | None, answers: list[Answer], transcript: list, version: str) -> dict:
    requirements = []
    for row in profile.get("requirements") or []:
        requirements.append({
            "id": row.get("requirement_id"),
            "label": row.get("requirement_text") or row.get("requirement_id"),
            "kind": "must",
            "status": row.get("status") or "not_discussed",
            "cvNote": row.get("cv_note"),
            "facts": list(row.get("facts") or []),
            "quotes": _quotes(row.get("quotes"), transcript),
        })
    gaps = []
    for gap in profile.get("gaps_clarified") or []:
        gaps.append({
            "id": gap.get("gap_id"),
            "explanation": gap.get("explanation") or "",
            "quotes": _quotes(gap.get("quotes"), transcript),
        })
    differences = _differences(profile, answers, transcript)
    logistics_raw = profile.get("logistics") or {}
    logistics = {
        "earliestStartText": logistics_raw.get("earliest_start_text"),
        "earliestStartDate": logistics_raw.get("earliest_start_date"),
        "hoursPerWeek": logistics_raw.get("hours_per_week"),
        "workFormatNote": logistics_raw.get("work_format_note"),
    }
    question_text = {q["id"]: q["text"] for q in plan_questions(plan)}
    clarified = []
    for answer in answers:
        if answer.kind != "answer":
            continue
        clarified.append({
            "questionId": answer.question_id,
            "questionText": question_text.get(answer.question_id, answer.question_id),
            "answerText": answer.summary or answer.quote or "",
        })
    return {
        "source": "rules",
        "version": version,
        "requirements": requirements,
        "gapsClarified": gaps,
        "differencesFromCv": differences,
        "logistics": logistics,
        "openPoints": list(profile.get("open_points") or []),
        "languagesUsedInCall": list(logistics_raw.get("languages_used_in_call") or []),
        "clarifiedFacts": clarified,
    }


def _differences(profile: dict, answers: list[Answer], transcript: list) -> list[dict]:
    rows = []
    for answer in answers:
        if answer.kind != "cv_difference":
            continue
        extra = answer.extra_json or {}
        quote = extra.get("quote") or answer.quote or ""
        rows.append({
            "requirementId": extra.get("requirement_id"),
            "topic": extra.get("topic") or answer.question_id,
            "cvSays": extra.get("cv_says") or "",
            "candidateSaid": extra.get("candidate_said") or answer.summary or "",
            "quote": quote,
            "quoteTurnId": _turn_for(quote, transcript),
        })
    if rows:
        return rows
    for diff in profile.get("differences_from_cv") or []:
        quotes = diff.get("quotes") or []
        quote = quotes[0].get("text") if quotes else ""
        turn = quotes[0].get("turn_id") if quotes else _turn_for(quote, transcript)
        rows.append({
            "requirementId": diff.get("requirement_id"),
            "topic": diff.get("topic") or "",
            "cvSays": diff.get("cv_says") or "",
            "candidateSaid": diff.get("candidate_said") or "",
            "quote": quote or "",
            "quoteTurnId": turn,
        })
    return rows


def _kind_by_requirement(job: Job | None) -> dict[str, str]:
    parsed = (job.parsed_json if job else None) or {}
    kinds = {}
    for req in parsed.get("requirements") or []:
        kinds[req.get("id")] = "nice" if req.get("type") == "nice" else "must"
    return kinds


def map_job(job: Job) -> dict:
    parsed = job.parsed_json or {}
    logistics = parsed.get("logistics") or {}
    requirements = parsed.get("requirements") or []
    languages = [
        item.get("language")
        for item in logistics.get("required_languages") or []
        if item.get("language")
    ]
    hours = logistics.get("hours_per_week")
    return {
        "id": str(job.id),
        "company": job.company or "",
        "title": job.title or parsed.get("title") or "",
        "location": parsed.get("location") or logistics.get("location") or "",
        "hoursPerWeek": hours if isinstance(hours, (int, float)) else 0,
        "startWindow": logistics.get("start_date") or "",
        "languages": languages,
        "mustHave": [req.get("text") or "" for req in requirements if req.get("type") == "must"],
        "niceToHave": [req.get("text") or "" for req in requirements if req.get("type") != "must"],
        "requirementsVersionId": f"job-{job.id}",
        "hiringOwner": "HR",
        "status": "open",
        "headcount": 1,
        "createdAt": iso(job.created_at),
        "langfuseUrl": job.langfuse_trace_url,
    }


def contract_provider(name: str | None) -> str:
    if name == "mazed":
        return "mazed"
    return "text"


def map_call(session: Session, call: Call, cand: Candidate | None = None) -> dict:
    cand = cand or session.get(Candidate, call.candidate_id)
    profile = latest_profile(session, call.candidate_id)
    plan_row = session.get(InterviewPlanRow, call.plan_id)
    plan = plan_row.plan_json if plan_row else {}
    answers = session.exec(select(Answer).where(Answer.call_id == call.id)).all()
    question_ids = [q["id"] for q in plan_questions(plan)]
    answered = {
        a.question_id for a in answers
        if a.question_id in question_ids and a.kind in {"answer", "logistics", "cv_difference"}
    }
    transcript = call.transcript_json or []
    spoke = any(turn.get("speaker") == "candidate" and (turn.get("text") or "").strip() for turn in transcript)
    status = _call_status(call, cand, profile is not None, spoke)
    settings = get_settings()
    return {
        "callId": str(call.id),
        "candidateId": str(call.candidate_id),
        "token": call.token,
        "provider": contract_provider(call.provider or settings.voice_provider),
        "fallbackFrom": None,
        "status": status,
        "candidateCallUrl": f"{settings.public_base_url}/call/{call.token}",
        "message": _call_message(status),
        "startedAt": iso(call.started_at),
        "endedAt": iso(call.ended_at),
        "finishReason": call.end_reason,
        "planProgress": {"current": len(answered), "total": max(len(question_ids), 1)},
        "candidateConnected": call.status == "IN_PROGRESS" or spoke,
    }


def _call_status(call: Call, cand: Candidate | None, has_profile: bool, spoke: bool) -> str:
    if call.status == "CREATED":
        return "waiting"
    if call.status == "IN_PROGRESS":
        return "in_progress"
    reason = (call.end_reason or "").lower()
    if "consent" in reason:
        return "no_consent"
    if reason in {"technical_issue", "failed", "error"}:
        return "failed"
    if not spoke:
        return "abandoned"
    if has_profile or (cand and cand.status in {"PROFILE_READY", "HR_DECIDED"}):
        return "completed"
    return "processing"


def _call_message(status: str) -> str:
    return {
        "waiting": "Anruf-Link bereit.",
        "created": "Anruf-Link bereit.",
        "connecting": "Verbindung wird aufgebaut.",
        "in_progress": "Gespräch läuft.",
        "processing": "Profil wird erstellt.",
        "completed": "Anruf beendet.",
        "failed": "Anruf fehlgeschlagen.",
        "no_consent": "Ohne Einwilligung beendet.",
        "abandoned": "Anruf nicht gestartet.",
    }.get(status, "Anruf-Link bereit.")


def cv_analysis(cv: dict | None) -> dict | None:
    """What the CV says, before any call: experience, skills, languages and what is unclear."""
    if not cv:
        return None
    return {
        "experience": [{"id": e.get("id"), "company": e.get("company"), "role": e.get("role"),
                        "start": e.get("start"), "end": e.get("end"), "description": e.get("description")}
                       for e in cv.get("experience") or []],
        "education": [{"id": e.get("id"), "institution": e.get("institution"), "degree": e.get("degree"),
                       "field": e.get("field"), "start": e.get("start"), "end": e.get("end")}
                      for e in cv.get("education") or []],
        "skills": [{"name": s.get("name"), "context": s.get("context")} for s in cv.get("skills") or []],
        "languages": [{"language": l.get("language"), "level": l.get("stated_level")}
                      for l in cv.get("languages") or []],
        "gaps": [{"id": g.get("id"), "start": g.get("start"), "end": g.get("end"), "months": g.get("months")}
                 for g in cv.get("gaps") or []],
        "vagueClaims": [{"id": v.get("id"), "text": v.get("text"), "whyUnclear": v.get("why_unclear")}
                        for v in cv.get("vague_claims") or []],
        "inconsistencies": [{"id": i.get("id"), "description": i.get("description")}
                            for i in cv.get("inconsistencies") or []],
    }


def _call_blocker_text(cand: Candidate, plan_row) -> str | None:
    from .pipeline import call_blocker

    reason = call_blocker(cand, plan_row)
    if not reason:
        return None
    if "CV analysis" in reason:
        return "Noch keine Lebenslauf-Analyse"
    if "no plan" in reason:
        return "Noch kein Gesprächsplan"
    return "Plan ohne Rückfragen"


def _cv_highlights(cv: dict | None) -> list[str]:
    if not cv:
        return []
    notes = []
    gaps = cv.get("gaps") or []
    if gaps:
        notes.append(f"Lücke im CV ({gaps[0].get('months')} Monate)")
    if cv.get("inconsistencies"):
        notes.append("Widerspruch im CV")
    vague = cv.get("vague_claims") or []
    if vague:
        notes.append(f"{len(vague)} vage Angabe{'n' if len(vague) > 1 else ''}")
    return notes or ["Keine Lücken oder Widersprüche im CV"]


def _highlights(profile: dict | None, german: bool, differs: bool, cv: dict | None = None) -> list[str]:
    if not profile:
        return _cv_highlights(cv)
    notes = []
    if differs:
        notes.append("Weicht vom CV ab")
    if german:
        notes.append("Teil des Anrufs auf Deutsch")
    if profile and profile.get("open_points"):
        count = len(profile["open_points"])
        notes.append("1 offener Punkt" if count == 1 else f"{count} offene Punkte")
    return notes


def _decision_record(decision: Decision | None) -> dict | None:
    if not decision or decision.action not in _DECISION_STATUS:
        return None
    return {
        "decision": decision.action,
        "decisionNote": decision.note,
        "reasonCodes": list(decision.reason_codes or []),
        "profileVersionAtDecision": decision.profile_version or "none",
        "overrideOpenPoints": bool(decision.override_open_points),
        "overrideReason": decision.override_reason,
        "decidedBy": decision.decided_by or "HR",
        "decidedAt": iso(decision.created_at),
    }


def candidate_out(session: Session, cand: Candidate) -> dict:
    job = session.get(Job, cand.job_id)
    plan_row = latest_plan(session, cand.id)
    plan = plan_row.plan_json if plan_row else None
    profile_row = latest_profile(session, cand.id)
    call = latest_call(session, cand.id)
    answers = session.exec(select(Answer).where(Answer.call_id == call.id)).all() if call else []
    transcript = (call.transcript_json or []) if call else []
    decision = latest_decision(session, cand.id)
    offer = session.exec(
        select(OfferRow).where(OfferRow.candidate_id == cand.id).order_by(OfferRow.id.desc())
    ).first()
    profile = None
    german = False
    if profile_row and profile_row.profile_json:
        raw = profile_row.profile_json
        profile = map_profile(raw, plan, list(answers), transcript, f"p{profile_row.id}")
        kinds = _kind_by_requirement(job)
        for req in profile["requirements"]:
            req["kind"] = kinds.get(req["id"], "must")
        segment = (raw.get("logistics") or {}).get("language_segment") or {}
        german = bool(segment.get("took_place") and segment.get("language") == "de")
    differs = bool(profile and profile.get("differencesFromCv"))
    status = public_status(cand, profile is not None, decision)
    traces = {
        "cv": cand.langfuse_trace_url,
        "plan": plan_row.langfuse_trace_url if plan_row else None,
        "call": call.langfuse_trace_url if call else None,
        "profile": profile_row.langfuse_trace_url if profile_row else None,
    }
    langfuse = traces["profile"] or traces["call"] or traces["plan"] or traces["cv"]
    start = None
    if profile and profile.get("logistics"):
        start = profile["logistics"].get("earliestStartDate")
    if offer and offer.start_date and status == "HIRED":
        start = offer.start_date
    hint = preprocessing_hint(cand) if status == "NEW" else None
    open_call = call if call and call.status != "ENDED" else None
    settings = get_settings()
    return {
        "id": str(cand.id),
        "slug": cand.slug or (slugify(cand.name) if cand.name else f"cand-{cand.id}"),
        "fullName": cand.name or "",
        "email": cand.email or "",
        "phone": cand.phone,
        "status": status,
        "roleTitle": (job.title if job else "") or "",
        "company": (job.company if job else "") or "",
        "jobId": str(cand.job_id),
        "requirementsVersionId": f"job-{cand.job_id}",
        "source": cand.source or "CV upload",
        "appliedAt": iso(cand.created_at),
        "assigneeId": cand.assignee_id,
        "highlights": _highlights(profile_row.profile_json if profile_row else None, german, differs, cand.cv_json),
        "cvAnalysis": cv_analysis(cand.cv_json),
        "callBlocker": _call_blocker_text(cand, plan_row),
        "analysisSource": (plan or {}).get("prepared_by", "grok_build") if plan else None,
        "openPointsAckAt": iso(cand.open_points_ack_at),
        "planQuestions": plan_questions(plan),
        "requirementCoverage": requirement_coverage(plan),
        "preprocessingHint": hint,
        "activeCallId": str(call.id) if call and status in {"CALL_READY", "IN_CALL"} else None,
        "callUrl": f"{settings.public_base_url}/call/{open_call.token}" if open_call else None,
        "langfuseUrl": langfuse,
        "langfuseUrls": traces,
        "duplicateClusterId": cand.duplicate_cluster_id,
        "cvFileName": cand.cv_file_name,
        "hasCv": bool(cand.cv_pdf_path),
        "profile": profile,
        "decision": decision.action if decision and decision.action in _DECISION_STATUS else None,
        "decisionRecord": _decision_record(decision),
        "decisionNote": decision.note if decision else None,
        "startDate": start,
        "germanSegmentInCall": german,
        "differsFromCv": differs,
        "transcript": [
            {
                "turnId": turn.get("turn_id"),
                "speaker": turn.get("speaker"),
                "text": turn.get("text") or "",
                "lang": turn.get("lang"),
            }
            for turn in transcript
        ],
        "updatedAt": iso(cand.updated_at),
    }


def dashboard_counts(session: Session) -> dict:
    candidates = session.exec(select(Candidate).order_by(Candidate.id)).all()
    mapped = [candidate_out(session, cand) for cand in candidates]
    def count(statuses: set[str]) -> int:
        return sum(1 for cand in mapped if cand["status"] in statuses)
    jobs = session.exec(select(Job)).all()
    return {
        "total": len(mapped),
        "intake": count({"NEW", "INCOMPLETE"}),
        "clarification": count({"PLANNED", "CALL_READY", "IN_CALL", "PROFILE_READY"}),
        "interview": count({"INVITED", "INTERVIEW_SCHEDULED", "INTERVIEW_DONE"}),
        "offer": count({"OFFER_DRAFT", "OFFER_SENT", "OFFER_ACCEPTED"}),
        "hired": count({"HIRED"}),
        "rejected": count({"REJECTED"}),
        "pooled": count({"POOLED"}),
        "readyToDecide": count({"PROFILE_READY"}),
        "openJobs": sum(1 for job in jobs if map_job(job)["status"] == "open"),
    }
