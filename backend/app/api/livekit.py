"""Candidate token for a Mazed Percept-1 call.

The token joins the room named by the call token and dispatches the
cv-followup agent. The call is audio only: the token may publish the microphone.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..config import Settings, get_settings
from ..db import get_session
from ..models import Call, Candidate
from ..voice.livekit_agent import AGENT_NAME

router = APIRouter()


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
        can_publish_sources=["microphone"],
    )
    return (
        AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
        .with_identity(identity)
        .with_name(name)
        .with_grants(grants)
        .with_room_config(RoomConfiguration(agents=[RoomAgentDispatch(agent_name=AGENT_NAME)]))
        .to_jwt()
    )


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
