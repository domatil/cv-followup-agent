"""Percept-1 LiveKit wiring. No network and no real keys."""
import asyncio
import time
from types import SimpleNamespace

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from backend.app.api.livekit import mint_candidate_token
from backend.app.config import ROOT, Settings, get_settings
from backend.app.db import engine as db_engine
from backend.app.db import init_db
from backend.app.main import app
from backend.app.models import Answer, Call, Candidate, EnrichedProfileRow, InterviewPlanRow, Job
from backend.app.voice.livekit_agent import (
    AGENT_NAME,
    GREETING,
    CallTranscript,
    build_call_tools,
    call_id_for_room,
    ensure_worker_keys,
    finish_reason_for_close,
    handle_participant_left,
    percept_keyterms,
    room_name_from,
)
from backend.app.voice.session import CallEngine
from seed.seed import main as seed
from tests.test_e2e import PIXEL

FAKE_SECRET = "test-secret-test-secret-test-secret"


def test_missing_key_names_and_worker_refusal():
    settings = Settings(
        mazed_api_key="",
        livekit_url="",
        livekit_api_key="present",
        livekit_api_secret="",
    )
    assert settings.missing_livekit_keys() == ["MAZED_API_KEY", "LIVEKIT_URL", "LIVEKIT_API_SECRET"]
    with pytest.raises(SystemExit) as exc:
        ensure_worker_keys(settings)
    message = str(exc.value)
    assert "MAZED_API_KEY" in message and "LIVEKIT_URL" in message
    assert "No call was started" in message
    assert "present" not in message


def test_room_name_and_greeting():
    assert GREETING == "Say the opening line and ask for consent"
    assert AGENT_NAME == "cv-followup"
    assert room_name_from(SimpleNamespace(room=SimpleNamespace(name="token-a"), job=None)) == "token-a"
    fallback = SimpleNamespace(room=SimpleNamespace(name=""), job=SimpleNamespace(room=SimpleNamespace(name="token-b")))
    assert room_name_from(fallback) == "token-b"


def _minimal_call() -> int:
    init_db()
    plan = {
        "requirement_coverage": [],
        "questions": [{
            "id": "Q4",
            "requirement_id": "R4",
            "source": "requirement",
            "source_ref": None,
            "question": "Haben Sie schon mit einem CRM-System gearbeitet?",
            "follow_up_if": None,
            "follow_up": None,
            "max_seconds": 25,
            "language": "de",
            "show_request": None,
        }],
        "language_check": {
            "language": "de",
            "requirement_id": "R1",
            "switch_before_question_id": "Q4",
            "transition_line": "Lassen Sie uns kurz auf Deutsch weitermachen.",
        },
        "logistics_questions": [],
        "opening": "Hello",
        "consent_question": "Is that okay?",
        "closing": "Goodbye",
    }
    cv_json = {
        "skills": [{"name": "Excel"}],
        "experience": [{"skills_mentioned": ["HubSpot CRM", "Excel"]}],
    }
    with Session(db_engine) as s:
        job = Job(title="Operations", company="Praterwerk GmbH", raw_text="Operations role",
                  parsed_json={"title": "Operations", "logistics": {}})
        s.add(job)
        s.commit()
        s.refresh(job)
        cand = Candidate(job_id=job.id, name="Sofia Marin", cv_text="cv", cv_json=cv_json, status="CALL_SENT")
        s.add(cand)
        s.commit()
        s.refresh(cand)
        plan_row = InterviewPlanRow(candidate_id=cand.id, plan_json=plan)
        s.add(plan_row)
        s.commit()
        s.refresh(plan_row)
        call = Call(candidate_id=cand.id, plan_id=plan_row.id, token=f"lk-{cand.id}-{plan_row.id}", provider="mazed")
        s.add(call)
        s.commit()
        s.refresh(call)
        return call.id


def test_english_prompt_keyterms_and_tools():
    engine = CallEngine(_minimal_call())
    plain = engine.system_prompt()
    english = engine.system_prompt(english_only=True)
    assert 'call switch_language("de")' in plain
    assert "Lassen Sie uns kurz auf Deutsch weitermachen." in plain
    assert "Skip the language check" in english
    assert "Do not call switch_language" in english
    assert "Ask this in English, with the same meaning: Haben Sie schon mit einem CRM-System gearbeitet?" in english
    assert '"language_check": null' in english
    assert "Language not checked in the call" in english
    assert "Lassen Sie uns kurz auf Deutsch weitermachen." not in english
    assert percept_keyterms(engine) == ["Praterwerk GmbH", "Sofia Marin", "Excel", "HubSpot CRM"]

    ended: list[str] = []

    async def _call():
        tools = {tool.id: tool for tool in build_call_tools(engine, on_end=ended.append)}
        assert {"save_answer", "note_cv_difference", "save_logistics", "save_visual_evidence", "end_interview"} <= set(tools)
        assert await tools["note_cv_difference"](
            topic="CRM",
            cv_says="The CV names HubSpot.",
            candidate_said="Used HubSpot for contacts.",
            quote="I used HubSpot for contacts.",
            requirement_id="R4",
        ) == {"ok": True}
        assert await tools["save_logistics"](
            earliest_start_text="first of February",
            earliest_start_date="2027-02-01",
            hours_per_week=38.5,
            work_format_note="Three office days.",
        ) == {"ok": True}
        bad = await tools["save_logistics"](earliest_start_date="18.12.2026")
        assert bad["ok"] is False
        await tools["end_interview"](reason="no_consent")

    asyncio.run(_call())
    assert ended == ["no_consent"]
    assert engine.end_reason == "no_consent"
    assert engine._persisted is True
    engine.finish("completed")
    with Session(db_engine) as s:
        call = s.get(Call, engine.call_id)
        kinds = {row.kind for row in s.exec(select(Answer).where(Answer.call_id == engine.call_id)).all()}
    assert kinds == {"cv_difference", "logistics"}
    assert call.end_reason == "no_consent"


def test_transcript_events_and_participant_leave():
    engine = CallEngine(_minimal_call())
    log = CallTranscript(engine)
    log.conversation_item(SimpleNamespace(role="assistant", text_content="Hello. Is that okay?"))
    log.user_transcript("Yes, that is fine.", is_final=False)
    log.user_transcript("Yes, that is fine.", is_final=True)
    log.conversation_item({"role": "user", "text": "Yes, that is fine."})
    log.conversation_item(SimpleNamespace(role="user", text_content="I can start in February."))
    engine.mark_started()
    assert [(t.speaker, t.text, t.lang) for t in engine.turns] == [
        ("agent", "Hello. Is that okay?", "en"),
        ("candidate", "Yes, that is fine.", "en"),
        ("candidate", "I can start in February.", "en"),
    ]
    assert handle_participant_left(engine, "percept-1-abc") is None
    assert engine._persisted is False
    assert handle_participant_left(engine, f"candidate-{engine.candidate_id}") == "candidate_request"
    assert handle_participant_left(engine, f"candidate-{engine.candidate_id}") == "candidate_request"
    if engine._profile_thread is not None:
        engine._profile_thread.join(timeout=10)
    with Session(db_engine) as s:
        call = s.get(Call, engine.call_id)
        profiles = s.exec(select(EnrichedProfileRow).where(EnrichedProfileRow.call_id == engine.call_id)).all()
    assert call.status == "ENDED" and call.end_reason == "candidate_request"
    assert profiles == []
    assert call_id_for_room(call.token) is None
    assert finish_reason_for_close(engine, "error") is None
    fresh = CallEngine(_minimal_call())
    assert finish_reason_for_close(fresh, "participant_disconnected") == "candidate_request"
    assert finish_reason_for_close(fresh, "error") == "technical_issue"
    assert finish_reason_for_close(fresh, "task_completed") == "completed"


def test_token_dispatch_and_snapshot_without_network(monkeypatch):
    monkeypatch.setenv("MAZED_API_KEY", "mzd_test_key_not_real")
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "test-key")
    monkeypatch.setenv("LIVEKIT_API_SECRET", FAKE_SECRET)
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            seed(reset=True)
            cands = client.get("/jobs/1/candidates").json()
            sofia = next(c for c in cands if c["name"] == "Sofia Marin")
            link = client.post(f"/candidates/{sofia['id']}/calls").json()["link"]
            token = link.rsplit("/", 1)[-1]
            with Session(db_engine) as s:
                call = s.exec(select(Call).where(Call.token == token)).one()
                call.provider = "mazed"
                s.add(call)
                s.commit()
                call_id = call.id
                identity = f"candidate-{call.candidate_id}"

            info = client.get(f"/call/{token}/info").json()
            assert info["provider"] == "mazed" and info["audio"] is True
            page = client.get(f"/call/{token}").text
            assert "livekit-client@2.16.1" in page
            script = (ROOT / "backend" / "app" / "static" / "call" / "call.js").read_text()
            assert 'provider === "mazed"' in script
            assert "setScreenShareEnabled(true)" in script
            assert "/snapshot" in script
            assert "registerTextStreamHandler" in script

            issued = client.get(f"/call/{token}/livekit")
            assert issued.status_code == 200
            body = issued.json()
            assert body["url"] == "wss://example.livekit.cloud"
            claims = jwt.decode(body["token"], FAKE_SECRET, algorithms=["HS256"])
            assert claims["sub"] == identity
            assert claims["video"]["room"] == token
            assert claims["video"]["canPublishSources"] == ["microphone", "screen_share", "screen_share_audio"]
            assert claims["roomConfig"]["agents"] == [{"agentName": AGENT_NAME}]
            assert call_id_for_room(token) == call_id

            direct = mint_candidate_token(
                get_settings(), identity=identity, name="Sofia Marin", room=token,
            )
            direct_claims = jwt.decode(direct, FAKE_SECRET, algorithms=["HS256"])
            assert direct_claims["roomConfig"]["agents"][0]["agentName"] == "cv-followup"

            shot = client.post(f"/call/{token}/snapshot", json={"image": PIXEL})
            assert shot.status_code == 200
            saved = shot.json()
            assert saved["question_id"] == "Q3"
            assert (ROOT / "data" / "snapshots" / f"call{call_id}_Q3.jpg").is_file()
            bad = client.post(f"/call/{token}/snapshot", json={"image": PIXEL, "question_id": "../x"})
            assert bad.status_code == 400

            with client.websocket_connect(f"/ws/call/{token}") as ws:
                msg = ws.receive_json()
            assert msg["type"] == "error" and "LiveKit" in msg["message"]
            assert client.get(f"/candidates/{sofia['id']}").json()["candidate"]["status"] == "CALL_SENT"

            engine = CallEngine(call_id)
            engine.mark_started()
            transcript = CallTranscript(engine)
            transcript.conversation_item(SimpleNamespace(
                role="assistant", text_content="Hello Sofia. Is it okay to ask a few questions?",
            ))
            quote = "I used Excel formulas for the weekly occupancy report."
            transcript.user_transcript(quote, is_final=True)
            transcript.conversation_item(SimpleNamespace(role="user", text_content=quote))

            async def _tools():
                tools = {tool.id: tool for tool in build_call_tools(engine)}
                await tools["save_answer"](question_id="Q3", summary=quote, quote=quote, language="en")
                await tools["save_visual_evidence"](
                    question_id="Q3",
                    description="A spreadsheet of weekly occupancy.",
                    visible_items=["Excel sheet"],
                )
                await tools["note_cv_difference"](
                    topic="Excel report",
                    cv_says="Weekly occupancy report in Excel.",
                    candidate_said="Uses Excel formulas for that report.",
                    quote=quote,
                    requirement_id="R6",
                )
                await tools["save_logistics"](
                    earliest_start_text="the first of February",
                    earliest_start_date="2027-02-01",
                    hours_per_week=38.5,
                )
                await tools["end_interview"](reason="completed")

            asyncio.run(_tools())
            if engine._profile_thread is not None:
                engine._profile_thread.join(timeout=30)

            detail = None
            for _ in range(50):
                detail = client.get(f"/candidates/{sofia['id']}").json()
                if detail["candidate"]["status"] == "PROFILE_READY":
                    break
                time.sleep(0.1)
            assert detail["candidate"]["status"] == "PROFILE_READY"
            assert detail["calls"][0]["transcript_json"][0]["speaker"] == "agent"
            assert any(t["speaker"] == "candidate" and t["lang"] == "en" for t in detail["calls"][0]["transcript_json"])
            visual = [a for a in detail["answers"] if a["kind"] == "visual_evidence"]
            assert visual and visual[0]["snapshot_url"]
            assert any(a["kind"] == "cv_difference" for a in detail["answers"])
            assert any(a["kind"] == "logistics" for a in detail["answers"])
            assert "Language not checked in the call" in detail["profile"]["open_points"]
            engine.finish("completed")
            with Session(db_engine) as s:
                profiles = s.exec(select(EnrichedProfileRow).where(EnrichedProfileRow.call_id == call_id)).all()
            assert len(profiles) == 1
    finally:
        get_settings.cache_clear()


def test_livekit_route_reports_missing_keys(monkeypatch):
    monkeypatch.setenv("MAZED_API_KEY", "")
    monkeypatch.setenv("LIVEKIT_URL", "")
    monkeypatch.setenv("LIVEKIT_API_KEY", "")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            seed(reset=True)
            sofia = next(c for c in client.get("/jobs/1/candidates").json() if c["name"] == "Sofia Marin")
            token = client.post(f"/candidates/{sofia['id']}/calls").json()["link"].rsplit("/", 1)[-1]
            res = client.get(f"/call/{token}/livekit")
        assert res.status_code == 503
        detail = res.json()["detail"]
        assert "MAZED_API_KEY" in detail and "LIVEKIT_URL" in detail
        assert "No call was started" in detail
        assert "token" not in res.json()
    finally:
        get_settings.cache_clear()
