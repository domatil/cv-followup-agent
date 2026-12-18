"""LiveKit worker for a Mazed Percept-1 candidate call.

The room name is the call token. Percept-1 speaks English only. This module
does not place a call on import. Start the worker with:

    python -m backend.app.voice.livekit_agent dev

The API (uvicorn backend.app.main:app --host 127.0.0.1 --port 8000) mints the candidate token.
Keys are read from settings. If a key is missing the worker stops before it
connects, and no call is started.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from collections.abc import Callable
from typing import Any, Literal

from sqlmodel import Session, select

from ..config import Settings, get_settings
from ..db import engine as db_engine
from ..models import Call
from .session import CallEngine

log = logging.getLogger(__name__)

CV_ANIMATION_S = 3.2  # length of the call page's zoom-and-mark animation
AGENT_NAME = "cv-followup"
GREETING = "Say the opening line and ask for consent"
GREETING_RETRY_S = 8.0


def greeting_instructions(engine: CallEngine) -> str:
    """Exact first turn: the plan's opening line, then the consent question."""
    plan = getattr(engine, "plan", None)
    opening = getattr(plan, "opening", "") if plan else ""
    consent = getattr(plan, "consent_question", "") if plan else ""
    if not opening or not consent:
        return GREETING
    return f'Start the call now. Say exactly: "{opening}" Then ask: "{consent}"'


def _has_candidate_mic(room: Any, identity: str) -> bool:
    participant = room.remote_participants.get(identity) if hasattr(room, "remote_participants") else None
    if participant is None:
        return False
    from livekit import rtc

    for pub in getattr(participant, "track_publications", {}).values():
        if getattr(pub, "kind", None) == rtc.TrackKind.KIND_AUDIO and getattr(pub, "subscribed", False):
            return True
    return False


async def wait_for_candidate_mic(room: Any, identity: str, timeout: float = 15.0) -> bool:
    """Wait until the candidate's microphone is subscribed, so the greeting is not lost."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if _has_candidate_mic(room, identity):
            return True
        await asyncio.sleep(0.2)
    return False


async def greet(session: Any, room: Any, engine: CallEngine, spoke: asyncio.Event) -> None:
    """Greet once the candidate can hear us. Retry once if the agent stays silent."""
    if not await wait_for_candidate_mic(room, f"candidate-{engine.candidate_id}"):
        log.warning("Candidate microphone not seen yet. Greeting anyway.")
    await asyncio.sleep(1.0)
    text = greeting_instructions(engine)
    for attempt in (1, 2):
        if spoke.is_set():
            return
        try:
            session.generate_reply(instructions=text)
        except Exception:
            log.exception("greeting request failed (attempt %s)", attempt)
        try:
            await asyncio.wait_for(spoke.wait(), timeout=GREETING_RETRY_S)
            return
        except asyncio.TimeoutError:
            log.warning("No agent speech %.0fs after greeting request (attempt %s)", GREETING_RETRY_S, attempt)
BROWSER_TOPIC = "cv-followup"
EndReason = Literal["completed", "candidate_request", "no_consent", "time_limit", "technical_issue", "wrong_person"]


def ensure_worker_keys(settings: Settings) -> None:
    """Stop before any connection when a LiveKit or Mazed key is missing."""
    missing = settings.missing_livekit_keys()
    if missing:
        raise SystemExit(
            "Cannot start the LiveKit agent. Missing "
            + ", ".join(missing)
            + ". Set them in .env. No call was started."
        )


def tool_names_from_cv(cv_json: dict | None) -> list[str]:
    """Skill and tool names from the CV, for speech recognition hints."""
    if not isinstance(cv_json, dict):
        return []
    names: list[str] = []

    def add(value: object) -> None:
        text = str(value).strip() if value is not None else ""
        if text and text not in names:
            names.append(text)

    for skill in cv_json.get("skills") or []:
        if isinstance(skill, dict):
            add(skill.get("name"))
    for experience in cv_json.get("experience") or []:
        if not isinstance(experience, dict):
            continue
        for mentioned in experience.get("skills_mentioned") or []:
            add(mentioned)
    return names


def percept_keyterms(engine: CallEngine) -> list[str]:
    """Company, candidate name, and tools named in the CV."""
    terms: list[str] = []
    for value in (engine.company, engine.candidate_name, *tool_names_from_cv(engine.cv_json)):
        text = (value or "").strip()
        if text and text not in terms:
            terms.append(text)
    return terms[:80]


def call_id_for_room(room_name: str) -> int | None:
    """The open call whose token is the LiveKit room name."""
    if not room_name:
        return None
    with Session(db_engine) as s:
        call = s.exec(select(Call).where(Call.token == room_name)).first()
        if not call or call.status == "ENDED":
            return None
        return call.id


def room_name_from(ctx: Any) -> str:
    room = getattr(ctx, "room", None)
    name = getattr(room, "name", None)
    if isinstance(name, str) and name:
        return name
    job = getattr(ctx, "job", None)
    job_room = getattr(job, "room", None)
    job_name = getattr(job_room, "name", None)
    return job_name if isinstance(job_name, str) else ""


class CallTranscript:
    """Store agent and candidate lines from AgentSession events.

    conversation_item_added covers both sides. user_input_transcribed is the
    final candidate line. The same sentence from both events is stored once.
    A later different sentence is kept.
    """

    def __init__(self, engine: CallEngine):
        self.engine = engine
        self._skip_matching_user_item = False

    def conversation_item(self, item: Any) -> None:
        role, text = _item_role_text(item)
        speaker = _speaker(role)
        if speaker is None or not text:
            return
        if speaker == "candidate" and self._skip_matching_user_item:
            self._skip_matching_user_item = False
            if _last_text(self.engine, "candidate") == text:
                return
        self.engine.add_turn(speaker, text, "en")

    def user_transcript(self, transcript: str, is_final: bool) -> None:
        if not is_final:
            return
        text = (transcript or "").strip()
        if not text:
            return
        if _last_text(self.engine, "candidate") == text:
            return
        self.engine.add_turn("candidate", text, "en")
        self._skip_matching_user_item = True


def bind_transcripts(session: Any, engine: CallEngine) -> CallTranscript:
    """Subscribe to the session conversation and transcription events."""
    transcript = CallTranscript(engine)

    @session.on("conversation_item_added")
    def _on_item(ev: Any) -> None:
        transcript.conversation_item(getattr(ev, "item", ev))

    @session.on("user_input_transcribed")
    def _on_user(ev: Any) -> None:
        transcript.user_transcript(getattr(ev, "transcript", ""), bool(getattr(ev, "is_final", False)))

    return transcript


def handle_participant_left(engine: CallEngine, identity: str) -> str | None:
    """Finish when the candidate leaves. Other participants are ignored."""
    if not str(identity).startswith("candidate-"):
        return None
    reason = engine.end_reason or "candidate_request"
    engine.finish(reason)
    return reason


def finish_reason_for_close(engine: CallEngine, reason: str | None) -> str | None:
    """Why to persist a session close. None when the call is already saved."""
    if engine._persisted:
        return None
    if engine.end_reason:
        return engine.end_reason
    if reason == "participant_disconnected":
        return "candidate_request"
    if reason in {"user_initiated", "task_completed"}:
        return "completed"
    return "technical_issue"


def build_call_tools(engine: CallEngine, *, on_end: Callable[[str], None] | None = None) -> list:
    """function_tool wrappers. Each one calls CallEngine.handle_tool."""
    from livekit.agents import function_tool

    @function_tool
    async def save_answer(question_id: str, summary: str, quote: str, language: Literal["en", "de"] = "en") -> dict:
        """Save the candidate's answer to one plan question.

        Args:
            question_id: Plan question id, such as Q1 or L1.
            summary: Neutral facts only, with no judgement.
            quote: The candidate's own words, verbatim.
            language: en or de. This call is English, so use en.
        """
        return engine.handle_tool(
            "save_answer",
            {"question_id": question_id, "summary": summary, "quote": quote, "language": language},
        )

    @function_tool
    async def note_cv_difference(
        topic: str,
        cv_says: str,
        candidate_said: str,
        quote: str,
        requirement_id: str | None = None,
    ) -> dict:
        """Record a factual difference between the CV and what the candidate said.

        Args:
            topic: Short name of the difference.
            cv_says: What the CV states.
            candidate_said: The candidate's account, as facts.
            quote: The candidate's own words, verbatim.
            requirement_id: Requirement id when the difference belongs to one, otherwise omit it.
        """
        return engine.handle_tool(
            "note_cv_difference",
            {
                "requirement_id": requirement_id,
                "topic": topic,
                "cv_says": cv_says,
                "candidate_said": candidate_said,
                "quote": quote,
            },
        )

    @function_tool
    async def save_logistics(
        earliest_start_text: str | None = None,
        earliest_start_date: str | None = None,
        hours_per_week: float | None = None,
        work_format_note: str | None = None,
    ) -> dict:
        """Save the start date, hours per week, and work format the candidate stated.

        Args:
            earliest_start_text: The start date in the candidate's words.
            earliest_start_date: YYYY-MM-DD when a calendar date was stated, otherwise omit it.
            hours_per_week: Hours per week when the candidate stated a number.
            work_format_note: Work format in the candidate's words, such as office days.
        """
        return engine.handle_tool(
            "save_logistics",
            {
                "earliest_start_text": earliest_start_text,
                "earliest_start_date": earliest_start_date,
                "hours_per_week": hours_per_week,
                "work_format_note": work_format_note,
            },
        )

    @function_tool
    async def switch_language(lang: Literal["en", "de"]) -> dict:
        """Switch the conversation language. Do not use this on an English-only call.

        Args:
            lang: en or de.
        """
        return engine.handle_tool("switch_language", {"lang": lang})

    @function_tool
    async def show_cv_passage(question_id: str) -> dict:
        """Call right before asking a plan question. The candidate's screen scrolls to the CV passage
        the question is about and highlights it. Pass L1 before the logistics questions to clear it.

        Args:
            question_id: Plan question id, for example Q1. L1 clears the highlight.
        """
        result = engine.handle_tool("show_cv_passage", {"question_id": question_id})
        if question_id.upper().startswith("Q") and result.get("ok"):
            await asyncio.sleep(CV_ANIMATION_S)  # speak only after the zoom-and-mark animation on the page
        return result

    @function_tool
    async def end_interview(reason: EndReason) -> dict:
        """End the call.

        Args:
            reason: completed, candidate_request, no_consent, time_limit, technical_issue, or wrong_person.
        """
        result = engine.handle_tool("end_interview", {"reason": reason})
        engine.finish(reason)
        if on_end is not None:
            on_end(reason)
        return result

    return [
        save_answer,
        note_cv_difference,
        save_logistics,
        switch_language,
        show_cv_passage,
        end_interview,
    ]


async def publish_browser_events(room: Any, engine: CallEngine) -> None:
    """Forward call control events, such as a language switch, to the call page."""
    while True:
        try:
            payload = await asyncio.wait_for(engine.outbox.get(), timeout=0.5)
        except asyncio.TimeoutError:
            if engine._persisted:
                return
            continue
        try:
            await room.local_participant.publish_data(
                json.dumps(payload), reliable=True, topic=BROWSER_TOPIC,
            )
        except Exception:
            log.exception("could not send a call event to the browser")


def _speaker(role: str | None) -> str | None:
    if role in {"assistant", "agent"}:
        return "agent"
    if role in {"user", "candidate"}:
        return "candidate"
    return None


def _item_role_text(item: Any) -> tuple[str | None, str]:
    if isinstance(item, dict):
        role = item.get("role")
        text = item.get("text_content") or item.get("text") or ""
    else:
        role = getattr(item, "role", None)
        text = getattr(item, "text_content", None) or ""
    return (str(role) if role else None, str(text).strip())


def _last_text(engine: CallEngine, speaker: str) -> str | None:
    for turn in reversed(engine.turns):
        if turn.speaker == speaker:
            return turn.text
    return None


def _realtime_model(engine: CallEngine, settings: Settings):
    from livekit.plugins import mazed

    # Audio only. This model is not given video.
    return mazed.realtime.RealtimeModel(
        voice="sophie",
        keyterms=percept_keyterms(engine),
        participant_identity=f"candidate-{engine.candidate_id}",
        api_key=settings.mazed_api_key,
        base_url=settings.mazed_base_url or None,
        livekit_url=settings.livekit_url,
        livekit_api_key=settings.livekit_api_key,
        livekit_api_secret=settings.livekit_api_secret,
    )


async def run_call(ctx: Any) -> None:
    """Join the room, run Percept-1, and persist the call when it ends."""
    from livekit.agents import Agent, AgentSession
    from livekit.agents.voice.room_io import RoomOptions

    settings = get_settings()
    missing = settings.missing_livekit_keys()
    if missing:
        log.error("Cannot start the Percept-1 call. Missing %s. No call was started.", ", ".join(missing))
        ctx.shutdown("missing credentials")
        return

    call_id = call_id_for_room(room_name_from(ctx))
    if call_id is None:
        log.error("No open call for this room. No call was started.")
        ctx.shutdown("unknown call")
        return

    engine = CallEngine(call_id)
    engine.mark_started()
    session = AgentSession(llm=_realtime_model(engine, settings))
    bind_transcripts(session, engine)

    def _shutdown(reason: str) -> None:
        # Let the tool return before the job stops.
        asyncio.get_running_loop().call_soon(lambda: ctx.shutdown(reason))

    @ctx.room.on("participant_disconnected")
    def _left(participant: Any) -> None:
        reason = handle_participant_left(engine, getattr(participant, "identity", ""))
        if reason:
            ctx.shutdown(reason)

    @session.on("close")
    def _closed(ev: Any) -> None:
        raw = getattr(getattr(ev, "reason", None), "value", None)
        if raw is None:
            raw = getattr(ev, "reason", None)
        chosen = finish_reason_for_close(engine, str(raw) if raw else None)
        if chosen:
            engine.finish(chosen)

    agent_spoke = asyncio.Event()

    @session.on("agent_state_changed")
    def _agent_state(ev: Any) -> None:
        if str(getattr(ev, "new_state", "")) == "speaking":
            agent_spoke.set()

    pump = asyncio.create_task(publish_browser_events(ctx.room, engine))

    async def _stop(_reason: str = "") -> None:
        # The profile build runs in a thread. Wait for it before the job process exits.
        thread = engine._profile_thread
        if thread is not None:
            await asyncio.to_thread(thread.join, 60)
        pump.cancel()
        try:
            await pump
        except asyncio.CancelledError:
            pass

    ctx.add_shutdown_callback(_stop)
    try:
        await session.start(
            agent=Agent(
                instructions=engine.system_prompt(english_only=True),
                tools=build_call_tools(engine, on_end=_shutdown),
            ),
            room=ctx.room,
            room_options=RoomOptions(audio_input=True, video_input=False),
        )
        await greet(session, ctx.room, engine, agent_spoke)
    except Exception:
        log.exception("Percept-1 session failed")
        engine.finish("technical_issue")
        ctx.shutdown("technical_issue")


async def entrypoint(ctx: Any) -> None:
    """Job entrypoint. Module level, so the job process can import it (macOS spawns jobs)."""
    await ctx.connect()
    await run_call(ctx)


def _load_worker():
    from livekit.agents import AgentServer, cli

    # Health port stays on loopback. Empty host would listen on every interface.
    server = AgentServer(host="127.0.0.1")
    server.rtc_session(agent_name=AGENT_NAME)(entrypoint)
    return server, cli


def main() -> None:
    settings = get_settings()
    ensure_worker_keys(settings)
    server, cli = _load_worker()
    server.update_options(
        ws_url=settings.livekit_url,
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
    )
    # The worker process and Percept-1 read these names. The values come from settings.
    os.environ["MAZED_API_KEY"] = settings.mazed_api_key
    os.environ["LIVEKIT_URL"] = settings.livekit_url
    os.environ["LIVEKIT_API_KEY"] = settings.livekit_api_key
    os.environ["LIVEKIT_API_SECRET"] = settings.livekit_api_secret
    cli.run_app(server)


if __name__ == "__main__":
    main()
