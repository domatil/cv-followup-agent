"""Candidate token and one screenshot for a Mazed Percept-1 call.

The token joins the room named by the call token and dispatches the
cv-followup agent. Publishing is limited to the microphone and screen share.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..config import Settings, get_settings
from ..db import get_session
from ..models import Answer, Call, Candidate
from ..voice.livekit_agent import AGENT_NAME
from ..voice.session import CallEngine

router = APIRouter()


class SnapshotIn(BaseModel):
    image: str
    question_id: str | None = None


def _call_by_token(s: Session, token: str) -> Call:
    call = s.exec(select(Call).where(Call.token == token)).first()
    if not call:
        raise HTTPException(404, "call link not found")
    return call


def mint_candidate_token(settings: Settings, *, identity: str, name: str, room: str) -> str:
    """Join token for the candidate, with dispatch for the cv-followup agent."""
    from livekit.api import AccessToken, RoomAgentDispatch, RoomConfiguration, VideoGrants

    grants = VideoGrants(
        room_join=True,
        room=room,
        can_publish=True,
        can_subscribe=True,
        can_publish_sources=["microphone", "screen_share", "screen_share_audio"],
    )
    return (
        AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
        .with_identity(identity)
        .with_name(name)
        .with_grants(grants)
        .with_room_config(RoomConfiguration(agents=[RoomAgentDispatch(agent_name=AGENT_NAME)]))
        .to_jwt()
    )


def _snapshot_question_id(engine: CallEngine, requested: str | None) -> str:
    text = (requested or "").strip()
    if text:
        return text
    shows = [q.id for q in engine.plan.questions if q.show_request]
    if len(shows) == 1:
        return shows[0]
    return "screen"


@router.get("/call/{token}/livekit")
def livekit_join(token: str, s: Session = Depends(get_session)):
    call = _call_by_token(s, token)
    if call.status == "ENDED":
        raise HTTPException(409, "This call link is no longer valid.")
    settings = get_settings()
    missing = settings.missing_livekit_keys()
    if missing:
        raise HTTPException(
            503,
            "LiveKit is not configured. Missing " + ", ".join(missing) + ". No call was started.",
        )
    cand = s.get(Candidate, call.candidate_id)
    if not cand:
        raise HTTPException(404, "candidate not found")
    jwt = mint_candidate_token(
        settings,
        identity=f"candidate-{cand.id}",
        name=cand.name,
        room=call.token,
    )
    return {"url": settings.livekit_url, "token": jwt}


@router.post("/call/{token}/snapshot")
def save_snapshot(token: str, body: SnapshotIn, s: Session = Depends(get_session)):
    call = _call_by_token(s, token)
    if not body.image.startswith("data:image/"):
        raise HTTPException(400, "image must be a data URL")
    engine = CallEngine(call.id)
    question_id = _snapshot_question_id(engine, body.question_id)
    try:
        url = engine.store_snapshot(question_id, body.image)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(400, "could not store the screenshot") from e
    rows = s.exec(
        select(Answer).where(
            Answer.call_id == call.id,
            Answer.kind == "visual_evidence",
            Answer.question_id == question_id,
        )
    ).all()
    for row in rows:
        if not row.snapshot_url:
            row.snapshot_url = url
            s.add(row)
    if rows:
        s.commit()
    return {"ok": True, "snapshot_url": url, "question_id": question_id}
