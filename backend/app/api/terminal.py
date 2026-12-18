"""Terminal UI contract. Every path is under /terminal and uses camelCase."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlmodel import Session, select

from ..agents.guardrails import protected_topic_hits
from ..config import get_settings
from ..db import get_session
from ..models import (
    ActivityEventRow,
    Candidate,
    CommMessageRow,
    Decision,
    InternalNoteRow,
    InterviewRoundRow,
    Job,
    OfferRow,
)
from ..services import pipeline
from ..services.activity import record_event
from ..services.pipeline import _unique_slug
from ..services.status import Status
from ..services.terminal_view import (
    candidate_out,
    dashboard_counts,
    find_candidate,
    iso,
    latest_profile,
    map_call,
    map_job,
    public_status,
)

router = APIRouter(prefix="/terminal")

REJECT_CODES = {
    "requirements_gap", "logistics_mismatch", "cv_inconsistency",
    "incomplete_followup", "interview_outcome", "other",
}
POOL_CODES = {"timing", "role_filled", "review_later"}
INVITE_CODES = {"facts_cleared", "logistics_ok", "proceed_interview"}
COMM_TEMPLATES = {
    "invite_interview": {
        "subject": "Einladung zum Gespräch - {{job}}",
        "body": "Guten Tag {{name}},\n\nwir laden Sie zum Gespräch für {{job}} ein.\n\nMit freundlichen Grüßen\nHR",
    },
    "reject_screening": {
        "subject": "Ihre Bewerbung - {{job}}",
        "body": "Guten Tag {{name}},\n\nvielen Dank für Ihre Bewerbung. Wir gehen diesmal nicht weiter.\n\nMit freundlichen Grüßen\nHR",
    },
    "pool_notice": {
        "subject": "Ihre Bewerbung - {{job}}",
        "body": "Guten Tag {{name}},\n\nvielen Dank für Ihre Bewerbung als {{job}}. Wir würden Ihre Unterlagen gerne "
                "in unserem Talentpool behalten und uns melden, wenn sich eine neue Möglichkeit ergibt. Wenn Sie das "
                "nicht möchten, antworten Sie bitte kurz auf diese Nachricht, dann löschen wir Ihre Daten.\n\n"
                "Mit freundlichen Grüßen\nHR",
    },
    "call_invite": {
        "subject": "Kurze Rückfragen zu Ihrer Bewerbung - {{job}}",
        "body": "(built per call, see call_invitation)",
    },
    "offer_sent": {
        "subject": "Angebot - {{job}}",
        "body": "Guten Tag {{name}},\n\nanbei unser Angebot für {{job}}.\n\nMit freundlichen Grüßen\nHR",
    },
}


def fail(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def _touch_now(cand: Candidate) -> None:
    cand.updated_at = datetime.now(timezone.utc)


class CallIn(BaseModel):
    allowFallback: bool | None = None
    providerPreference: str | None = None


class DecideIn(BaseModel):
    decision: str
    note: str | None = None
    reasonCodes: list[str] = []
    overrideOpenPoints: bool | None = None
    overrideReason: str | None = None
    sendCommunication: bool | None = None


class NoteIn(BaseModel):
    body: str


class IntakeIn(BaseModel):
    fullName: str = ""
    email: str = ""
    phone: str | None = None
    jobId: str = ""
    source: str = "Direct apply"
    cvFileName: str | None = None
    incomplete: bool | None = None


class MessageIn(BaseModel):
    templateId: str


class ScheduleIn(BaseModel):
    scheduledAt: str
    location: str | None = None


class InterviewPatch(BaseModel):
    interviewId: str
    outcome: str
    notes: str | None = None


class OfferIn(BaseModel):
    action: str


@router.get("/health")
def health():
    settings = get_settings()
    provider = settings.voice_provider if settings.voice_provider in {"mazed", "text", "grok"} else "text"
    return {
        "ok": True,
        "mode": "backend",
        "voiceProvider": provider,
        "livekitConfigured": bool(settings.livekit_url and settings.livekit_api_key and settings.livekit_api_secret),
        "langfuseConfigured": bool(settings.langfuse_enabled),
    }


@router.get("/dashboard")
def dashboard(s: Session = Depends(get_session)):
    return dashboard_counts(s)


@router.get("/jobs")
def jobs(s: Session = Depends(get_session)):
    rows = s.exec(select(Job).order_by(Job.id.desc())).all()
    return [map_job(job) for job in rows]


@router.get("/jobs/{job_id}")
def job_detail(job_id: str, s: Session = Depends(get_session)):
    if not job_id.isdigit():
        return fail(404, "Stelle nicht gefunden")
    job = s.get(Job, int(job_id))
    if not job:
        return fail(404, "Stelle nicht gefunden")
    return map_job(job)


@router.get("/candidates")
def candidates(s: Session = Depends(get_session)):
    rows = s.exec(select(Candidate).order_by(Candidate.id)).all()
    return [candidate_out(s, cand) for cand in rows]


@router.get("/candidates/{candidate_id}")
def candidate_detail(candidate_id: str, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    return candidate_out(s, cand)


@router.post("/analyze-pending")
def analyze_pending_route(s: Session = Depends(get_session)):
    """Run the intake agent now: analyse every waiting application, prepare document requests."""
    return pipeline.analyze_pending(s)


@router.post("/candidates/{candidate_id}/reload")
def reload_candidate(candidate_id: str, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    try:
        cand = pipeline.reload_candidate(s, cand.id)
    except ValueError as exc:
        return fail(409, str(exc))
    record_event(s, cand.id, "preprocessing.reloaded", {"to": "PLANNED"},
                 actor_type="human", actor_id="HR")
    s.commit()
    s.refresh(cand)
    return candidate_out(s, cand)


def call_invitation(cand, job_title: str, company: str, link: str, provider: str) -> dict:
    """Candidate email with the call link. Stored as a stub, HR sends it from their own mail client."""
    first = (cand.name or "").strip()
    language = ("Das Gespräch findet auf Englisch statt.\n\n" if provider == "mazed" else "")
    body = (
        f"Guten Tag {first},\n\n"
        f"vielen Dank für Ihre Bewerbung als {job_title} bei {company}.\n\n"
        "Zu einigen Angaben in Ihrem Lebenslauf haben wir ein paar kurze Rückfragen. "
        "Über den folgenden Link führen Sie ein etwa fünfminütiges Gespräch mit unserem KI-Assistenten:\n\n"
        f"{link}\n\n"
        "Das Gespräch ist nur Audio, ohne Kamera und ohne Bildschirmfreigabe. Es wird aufgezeichnet und "
        "transkribiert, damit unser HR-Team Ihre Antworten nachlesen kann. Der Assistent trifft keine "
        "Entscheidungen, das macht ausschließlich unser HR-Team.\n\n"
        f"{language}"
        "Sie können den Link jederzeit in den nächsten Tagen öffnen, am besten in Chrome mit Mikrofon.\n\n"
        f"Mit freundlichen Grüßen\nHR-Team {company}"
    )
    return {"subject": f"Kurze Rückfragen zu Ihrer Bewerbung - {job_title}", "body": body}


@router.post("/candidates/{candidate_id}/call")
def create_call(candidate_id: str, body: CallIn | None = None, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    if cand.status == Status.NEW.value:
        return fail(409, "Zuerst den Plan laden.")
    if cand.status == Status.IN_CALL.value:
        return fail(409, "Es läuft bereits ein Anruf.")
    preference = (body.providerPreference if body else None) or "auto"
    if preference not in {"auto", "mazed", "text"}:
        return fail(400, "providerPreference muss auto, mazed oder text sein.")
    try:
        call = pipeline.create_call(s, cand.id)
    except ValueError as exc:
        text = str(exc)
        if "no plan" in text:
            return fail(409, "Noch kein Gesprächsplan.")
        if "no CV analysis" in text:
            return fail(409, "Noch keine Lebenslauf-Analyse. Ohne Analyse ruft der Agent nicht an.")
        if "no clarification questions" in text:
            return fail(409, "Der Plan hat keine Rückfragen. Ohne konkrete Fragen ruft der Agent nicht an.")
        if "maximum" in text:
            return fail(409, "Maximale Anzahl an Anrufversuchen erreicht.")
        return fail(400, text)
    if preference in {"mazed", "text"}:
        call.provider = preference
        s.add(call)
        s.commit()
        s.refresh(call)
    out = map_call(s, call)
    job = s.get(Job, cand.job_id)
    mail = call_invitation(cand, job.title if job else "", get_settings().company_name,
                           out["candidateCallUrl"], call.provider)
    if not protected_topic_hits(mail["subject"] + " " + mail["body"]):
        now = datetime.now(timezone.utc)
        row = CommMessageRow(candidate_id=cand.id, channel="email", template_id="call_invite",
                             subject=mail["subject"], body=mail["body"], status="sent_stub",
                             created_at=now, sent_at=now)
        s.add(row)
        s.flush()
        record_event(s, cand.id, "communication.sent",
                     {"templateId": "call_invite", "messageId": str(row.id), "callId": str(call.id)},
                     actor_type="human", actor_id="HR")
        s.commit()
        out["invitation"] = {"to": cand.email or "", "subject": mail["subject"], "body": mail["body"],
                             "messageId": str(row.id)}
    return out


@router.get("/calls/{call_id}")
def get_call(call_id: str, s: Session = Depends(get_session)):
    from ..models import Call

    if not call_id.isdigit():
        return fail(404, "Anruf nicht gefunden")
    call = s.get(Call, int(call_id))
    if not call:
        return fail(404, "Anruf nicht gefunden")
    return map_call(s, call)


@router.get("/candidates/{candidate_id}/events")
def events(candidate_id: str, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    rows = s.exec(
        select(ActivityEventRow).where(ActivityEventRow.candidate_id == cand.id).order_by(ActivityEventRow.id)
    ).all()
    return [
        {
            "eventId": str(row.id),
            "occurredAt": iso(row.occurred_at),
            "candidateId": str(row.candidate_id),
            "actorType": row.actor_type,
            "actorId": row.actor_id,
            "eventType": row.event_type,
            "payload": row.payload or {},
        }
        for row in rows
    ]


@router.get("/candidates/{candidate_id}/neighbors")
def neighbors(candidate_id: str, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    ids = [row.id for row in s.exec(select(Candidate).order_by(Candidate.id)).all()]
    index = ids.index(cand.id)
    prev_id = str(ids[index - 1]) if index > 0 else None
    next_id = str(ids[index + 1]) if index + 1 < len(ids) else None
    return {"prevId": prev_id, "nextId": next_id}


@router.post("/candidates/{candidate_id}/decide")
def decide(candidate_id: str, body: DecideIn, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    if body.decision not in {"invite", "reject", "pool"}:
        return fail(400, "decision must be invite, reject or pool")
    if cand.status == Status.IN_CALL.value:
        return fail(409, "Während des Anrufs keine Entscheidung.")
    if cand.status != Status.PROFILE_READY.value:
        return fail(409, "Profil noch nicht bereit.")
    profile_row = latest_profile(s, cand.id)
    profile = candidate_out(s, cand).get("profile") or {}
    open_points = profile.get("openPoints") or []
    must_open = [
        req for req in profile.get("requirements") or []
        if req.get("kind") == "must" and req.get("status") == "not_discussed"
    ]
    needs_override = bool(open_points or must_open)
    if needs_override and cand.open_points_ack_at and not (body.overrideReason or "").strip():
        # HR read and acknowledged the open points; that acknowledgement is the recorded reason.
        body.overrideOpenPoints = True
        body.overrideReason = "Offene Punkte von HR gelesen und bestätigt"
    if body.decision in {"invite", "pool"} and needs_override and not body.overrideOpenPoints:
        return fail(409, "Offene Muss-Punkte. Override mit Begründung nötig, oder zuerst bestätigen.")
    if body.decision in {"invite", "pool"} and needs_override and not (body.overrideReason or "").strip():
        return fail(400, "Override braucht eine Begründung.")
    codes = [code for code in body.reasonCodes if code]
    if body.decision == "reject" and not codes:
        return fail(400, "Absage oder Pool braucht mindestens einen Grundcode.")
    if body.decision == "pool" and not codes:
        return fail(400, "Absage oder Pool braucht mindestens einen Grundcode.")
    allowed = REJECT_CODES if body.decision == "reject" else POOL_CODES if body.decision == "pool" else INVITE_CODES
    if codes and any(code not in allowed for code in codes):
        return fail(400, "Unbekannter Grundcode.")
    version = f"p{profile_row.id}" if profile_row else "none"
    cand.status = Status.HR_DECIDED.value
    cand.terminal_status = {"invite": "INVITED", "reject": "REJECTED", "pool": "POOLED"}[body.decision]
    _touch_now(cand)
    decision = Decision(
        candidate_id=cand.id,
        action=body.decision,
        decided_by="HR",
        note=body.note,
        reason_codes=codes,
        profile_version=version,
        override_open_points=bool(body.overrideOpenPoints),
        override_reason=(body.overrideReason or "").strip() or None,
    )
    record_event(
        s, cand.id, "decision.recorded",
        {"decision": body.decision, "reasonCodes": codes, "profileVersion": version},
        actor_type="human", actor_id="HR",
    )
    record_event(
        s, cand.id, "case.status_changed",
        {"from": "PROFILE_READY", "to": cand.terminal_status},
        actor_type="human", actor_id="HR",
    )
    s.add_all([decision, cand])
    s.commit()
    s.refresh(cand)
    if body.sendCommunication is not False:
        template_id = {"invite": "invite_interview", "reject": "reject_screening",
                       "pool": "pool_notice"}[body.decision]
        _store_message(s, cand, template_id)
    return candidate_out(s, cand)


@router.get("/candidates/{candidate_id}/notes")
def list_notes(candidate_id: str, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    rows = s.exec(
        select(InternalNoteRow).where(InternalNoteRow.candidate_id == cand.id).order_by(InternalNoteRow.id)
    ).all()
    return [
        {"id": str(row.id), "body": row.body, "authorId": row.author_id, "createdAt": iso(row.created_at)}
        for row in rows
    ]


@router.post("/candidates/{candidate_id}/notes")
def add_note(candidate_id: str, body: NoteIn, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    text = (body.body or "").strip()
    if not text:
        return fail(400, "Notiz ist leer.")
    note = InternalNoteRow(candidate_id=cand.id, body=text, author_id="HR")
    s.add(note)
    s.flush()
    record_event(s, cand.id, "note.added", {"noteId": str(note.id)}, actor_type="human", actor_id="HR")
    s.commit()
    s.refresh(note)
    return {"id": str(note.id), "body": note.body, "authorId": note.author_id, "createdAt": iso(note.created_at)}


@router.post("/candidates/{candidate_id}/ack-open-points")
def ack_open_points(candidate_id: str, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    cand.open_points_ack_at = datetime.now(timezone.utc)
    cand.open_points_ack_by = "HR"
    record_event(
        s, cand.id, "open_points.acknowledged",
        {"at": iso(cand.open_points_ack_at)},
        actor_type="human", actor_id="HR",
    )
    s.add(cand)
    s.commit()
    return {"acknowledgedAt": iso(cand.open_points_ack_at), "actorId": "HR"}


@router.post("/intake")
def intake(body: IntakeIn, s: Session = Depends(get_session)):
    if not body.fullName.strip() or not body.email.strip() or not body.jobId:
        return fail(400, "Name, E-Mail und Stelle sind Pflicht.")
    if not str(body.jobId).isdigit() or not s.get(Job, int(body.jobId)):
        return fail(404, "Stelle nicht gefunden")
    job_id = int(body.jobId)
    email = body.email.strip().lower()
    name = body.fullName.strip()
    duplicate = _duplicate_id(s, job_id, email, name)
    cand = Candidate(
        job_id=job_id,
        name=name,
        email=email,
        phone=(body.phone or "").strip() or None,
        source=body.source.strip() or "Direct apply",
        status=Status.NEW.value,
        terminal_status="INCOMPLETE" if body.incomplete else None,
        cv_file_name=body.cvFileName,
        duplicate_cluster_id=f"dup-{duplicate}" if duplicate else None,
    )
    s.add(cand)
    s.flush()
    cand.slug = _unique_slug(s, cand, name)
    record_event(
        s, cand.id, "application.intake",
        {"jobId": str(job_id), "incomplete": bool(body.incomplete), "duplicateOf": str(duplicate) if duplicate else None},
        actor_type="human", actor_id="HR",
    )
    record_event(s, cand.id, "case.created", {"jobId": str(job_id)}, actor_type="human", actor_id="HR")
    s.add(cand)
    s.commit()
    s.refresh(cand)
    return JSONResponse(candidate_out(s, cand), status_code=201)


@router.post("/candidates/{candidate_id}/complete")
def complete_incomplete(candidate_id: str, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    if cand.terminal_status == "INCOMPLETE":
        cand.terminal_status = None
        _touch_now(cand)
        record_event(s, cand.id, "case.status_changed", {"from": "INCOMPLETE", "to": "NEW"},
                     actor_type="human", actor_id="HR")
        s.add(cand)
        s.commit()
        s.refresh(cand)
    return candidate_out(s, cand)


@router.post("/candidates/{candidate_id}/hold")
def hold_candidate(candidate_id: str, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    if cand.status == Status.IN_CALL.value:
        return fail(409, "Während des Anrufs kann der Fall nicht pausiert werden.")
    previous = public_status(cand, latest_profile(s, cand.id) is not None, None)
    cand.terminal_status = "ON_HOLD"
    _touch_now(cand)
    record_event(s, cand.id, "case.status_changed", {"from": previous, "to": "ON_HOLD"},
                 actor_type="human", actor_id="HR")
    s.add(cand)
    s.commit()
    s.refresh(cand)
    return candidate_out(s, cand)


@router.get("/candidates/{candidate_id}/messages")
def list_messages(candidate_id: str, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    rows = s.exec(
        select(CommMessageRow).where(CommMessageRow.candidate_id == cand.id).order_by(CommMessageRow.id.desc())
    ).all()
    return [_message_out(row) for row in rows]


@router.post("/candidates/{candidate_id}/messages")
def send_message(candidate_id: str, body: MessageIn, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    if body.templateId not in COMM_TEMPLATES:
        return fail(400, "Unbekannte Vorlage.")
    message = _store_message(s, cand, body.templateId)
    if isinstance(message, JSONResponse):
        return message
    return message


@router.get("/candidates/{candidate_id}/interviews")
def list_interviews(candidate_id: str, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    rows = s.exec(
        select(InterviewRoundRow).where(InterviewRoundRow.candidate_id == cand.id).order_by(InterviewRoundRow.id.desc())
    ).all()
    return [_interview_out(row) for row in rows]


@router.post("/candidates/{candidate_id}/interviews")
def schedule_interview(candidate_id: str, body: ScheduleIn, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    status = candidate_out(s, cand)["status"]
    if status not in {"INVITED", "INTERVIEW_SCHEDULED", "INTERVIEW_DONE"}:
        return fail(409, "Erst nach Einladung.")
    if not (body.scheduledAt or "").strip():
        return fail(400, "Termin fehlt.")
    row = InterviewRoundRow(
        candidate_id=cand.id,
        scheduled_at=body.scheduledAt.strip(),
        location=(body.location or "Wien / Video").strip(),
        interviewers=["HR"],
        status="planned",
    )
    cand.terminal_status = "INTERVIEW_SCHEDULED"
    _touch_now(cand)
    s.add(row)
    s.flush()
    record_event(
        s, cand.id, "interview.scheduled",
        {"interviewId": str(row.id), "scheduledAt": row.scheduled_at},
        actor_type="human", actor_id="HR",
    )
    s.add(cand)
    s.commit()
    s.refresh(row)
    return _interview_out(row)


@router.patch("/candidates/{candidate_id}/interviews")
def complete_interview(candidate_id: str, body: InterviewPatch, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    if not body.interviewId.isdigit():
        return fail(404, "Interview nicht gefunden")
    row = s.get(InterviewRoundRow, int(body.interviewId))
    if not row or row.candidate_id != cand.id:
        return fail(404, "Interview nicht gefunden")
    if body.outcome not in {"proceed", "reject", "pool", "undecided"}:
        return fail(400, "Ergebnis muss proceed, reject, pool oder undecided sein.")
    row.status = "done"
    row.outcome = body.outcome
    row.notes = body.notes
    row.updated_at = datetime.now(timezone.utc)
    if body.outcome == "proceed":
        cand.terminal_status = "OFFER_DRAFT"
        _ensure_offer(s, cand)
    elif body.outcome == "reject":
        cand.terminal_status = "REJECTED"
    elif body.outcome == "pool":
        cand.terminal_status = "POOLED"
    else:
        cand.terminal_status = "INTERVIEW_DONE"
    _touch_now(cand)
    record_event(
        s, cand.id, "interview.completed",
        {"interviewId": str(row.id), "outcome": body.outcome},
        actor_type="human", actor_id="HR",
    )
    s.add_all([row, cand])
    s.commit()
    s.refresh(row)
    return _interview_out(row)


@router.get("/candidates/{candidate_id}/offer")
def get_offer(candidate_id: str, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    row = _latest_offer(s, cand.id)
    return _offer_out(row) if row else None


@router.post("/candidates/{candidate_id}/offer")
def update_offer(candidate_id: str, body: OfferIn, s: Session = Depends(get_session)):
    cand = find_candidate(s, candidate_id)
    if not cand:
        return fail(404, "Kandidat nicht gefunden")
    if body.action not in {"send", "accept", "decline", "hire"}:
        return fail(400, "Aktion muss send, accept, decline oder hire sein.")
    row = _ensure_offer(s, cand)
    if body.action == "send":
        row.status = "sent"
        cand.terminal_status = "OFFER_SENT"
    elif body.action == "accept":
        row.status = "accepted"
        cand.terminal_status = "OFFER_ACCEPTED"
    elif body.action == "decline":
        row.status = "declined"
        cand.terminal_status = "OFFER_DECLINED"
    else:
        row.status = "accepted"
        cand.terminal_status = "HIRED"
        if not row.start_date:
            profile = candidate_out(s, cand).get("profile") or {}
            row.start_date = (profile.get("logistics") or {}).get("earliestStartDate")
    row.updated_at = datetime.now(timezone.utc)
    _touch_now(cand)
    record_event(
        s, cand.id, "offer.updated",
        {"offerId": str(row.id), "status": row.status, "action": body.action},
        actor_type="human", actor_id="HR",
    )
    if body.action == "hire":
        record_event(s, cand.id, "hire.completed", {"startDate": row.start_date},
                     actor_type="human", actor_id="HR")
    s.add_all([row, cand])
    s.commit()
    s.refresh(row)
    s.refresh(cand)
    if body.action == "send":
        _store_message(s, cand, "offer_sent")
    return {"candidate": candidate_out(s, cand), "offer": _offer_out(row)}


def _duplicate_id(session: Session, job_id: int, email: str, name: str) -> int | None:
    name_l = name.strip().lower()
    for other in session.exec(select(Candidate).where(Candidate.job_id == job_id)).all():
        if email and (other.email or "").lower() == email:
            return other.id
        if name_l and (other.name or "").strip().lower() == name_l:
            return other.id
    return None


def _fill(template: str, cand: Candidate, session: Session) -> str:
    job = session.get(Job, cand.job_id)
    title = job.title if job else ""
    return template.replace("{{name}}", cand.name or "").replace("{{job}}", title or "")


def _store_message(session: Session, cand: Candidate, template_id: str):
    template = COMM_TEMPLATES[template_id]
    subject = _fill(template["subject"], cand, session)
    body = _fill(template["body"], cand, session)
    if protected_topic_hits(f"{subject}\n{body}"):
        return fail(400, "Die Nachricht erwähnt ein geschütztes Thema und wird nicht gespeichert.")
    now = datetime.now(timezone.utc)
    row = CommMessageRow(
        candidate_id=cand.id,
        channel="email",
        template_id=template_id,
        subject=subject,
        body=body,
        status="sent_stub",
        sent_at=now,
    )
    session.add(row)
    session.flush()
    record_event(
        session, cand.id, "communication.sent",
        {"messageId": str(row.id), "templateId": template_id, "status": "sent_stub"},
        actor_type="human", actor_id="HR",
    )
    session.commit()
    session.refresh(row)
    return _message_out(row)


def _message_out(row: CommMessageRow) -> dict:
    return {
        "id": str(row.id),
        "candidateId": str(row.candidate_id),
        "channel": row.channel,
        "templateId": row.template_id,
        "subject": row.subject,
        "body": row.body,
        "status": row.status,
        "createdAt": iso(row.created_at),
        "sentAt": iso(row.sent_at),
    }


def _interview_out(row: InterviewRoundRow) -> dict:
    return {
        "id": str(row.id),
        "candidateId": str(row.candidate_id),
        "scheduledAt": row.scheduled_at,
        "location": row.location,
        "interviewers": list(row.interviewers or []),
        "status": row.status,
        "outcome": row.outcome,
        "notes": row.notes,
        "updatedAt": iso(row.updated_at),
    }


def _latest_offer(session: Session, candidate_id: int) -> OfferRow | None:
    return session.exec(
        select(OfferRow).where(OfferRow.candidate_id == candidate_id).order_by(OfferRow.id.desc())
    ).first()


def _ensure_offer(session: Session, cand: Candidate) -> OfferRow:
    row = _latest_offer(session, cand.id)
    if row:
        return row
    job = session.get(Job, cand.job_id)
    profile = candidate_out(session, cand).get("profile") or {}
    start = (profile.get("logistics") or {}).get("earliestStartDate")
    row = OfferRow(
        candidate_id=cand.id,
        title=job.title if job else "",
        salary_text="nach Vereinbarung",
        start_date=start,
        status="draft",
    )
    session.add(row)
    session.flush()
    record_event(session, cand.id, "offer.updated", {"offerId": str(row.id), "status": "draft"},
                 actor_type="human", actor_id="HR")
    return row


def _offer_out(row: OfferRow) -> dict:
    return {
        "id": str(row.id),
        "candidateId": str(row.candidate_id),
        "title": row.title,
        "salaryText": row.salary_text,
        "startDate": row.start_date,
        "status": row.status,
        "updatedAt": iso(row.updated_at),
    }
