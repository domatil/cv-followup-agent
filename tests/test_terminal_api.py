"""Terminal contract: camelCase shapes under /terminal, no scores, no visual fields."""
import json
import re

from fastapi.testclient import TestClient
from sqlmodel import Session

from backend.app.agents import fixtures
from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Call, Candidate, EnrichedProfileRow
from seed.seed import main as seed

FORBIDDEN_KEY = re.compile(r"fit|score|rating|recommend|snapshot|visual", re.I)
SNAKE = re.compile(r"^[a-z0-9]+_[a-z0-9_]+$")


def _clean(obj):
    if isinstance(obj, dict):
        for key, value in obj.items():
            assert FORBIDDEN_KEY.search(key) is None, key
            assert not SNAKE.match(key), key
            assert key not in {"snapshotUrl", "visualEvidence"}
            _clean(value)
    elif isinstance(obj, list):
        for item in obj:
            _clean(item)


def _seeded():
    seed(reset=True)
    client = TestClient(app)
    rows = client.get("/terminal/candidates").json()
    by_name = {row["fullName"]: row for row in rows}
    return client, by_name


def test_health_cors_and_existing_routes_stay():
    with TestClient(app) as client:
        health = client.get("/terminal/health", headers={"Origin": "http://127.0.0.1:4317"})
        assert health.status_code == 200
        body = health.json()
        assert body["ok"] is True and body["mode"] == "backend"
        assert body["voiceProvider"] in {"mazed", "text", "grok"}
        assert isinstance(body["livekitConfigured"], bool)
        assert isinstance(body["langfuseConfigured"], bool)
        assert health.headers["access-control-allow-origin"] == "http://127.0.0.1:4317"
        assert "key" not in json.dumps(body).lower() or "livekitConfigured" in body
        root = client.get("/health").json()
        assert root["ok"] is True and "llm_mode" in root and root.get("mode") != "backend"


def test_candidates_jobs_dashboard_and_call_shapes():
    with TestClient(app) as client:
        seed(reset=True)
        listed = client.get("/terminal/candidates")
        assert listed.status_code == 200
        rows = listed.json()
        _clean(rows)
        names = {row["fullName"] for row in rows}
        assert names == {"Lena Hofbauer", "Marek Novak", "Sofia Marin"}
        sofia = next(row for row in rows if row["fullName"] == "Sofia Marin")
        assert sofia["status"] == "PLANNED"
        assert sofia["id"].isdigit()
        assert all(q["source"] != "show_request" for q in sofia["planQuestions"])
        assert {q["source"] for q in sofia["planQuestions"]} >= {"gap", "inconsistency", "language_check", "logistics"}
        assert sofia["requirementCoverage"]
        assert {row["coverage"] for row in sofia["requirementCoverage"]} >= {"in CV", "unclear", "not in CV"}
        assert sofia["profile"] is None
        assert "visualEvidence" not in json.dumps(sofia)
        assert "snapshotUrl" not in json.dumps(sofia)

        by_slug = client.get(f"/terminal/candidates/{sofia['slug']}")
        assert by_slug.status_code == 200
        assert by_slug.json()["id"] == sofia["id"]

        jobs = client.get("/terminal/jobs").json()
        _clean(jobs)
        assert jobs and "mustHave" in jobs[0] and "niceToHave" in jobs[0]
        one = client.get(f"/terminal/jobs/{jobs[0]['id']}").json()
        assert one["title"] and one["status"] == "open"
        legacy = client.get("/jobs").json()
        assert "parsed_json" in legacy[0]
        assert "mustHave" not in legacy[0]

        dash = client.get("/terminal/dashboard").json()
        assert dash["total"] == 3
        assert dash["clarification"] == 3
        assert dash["readyToDecide"] == 0
        assert dash["openJobs"] == 1
        assert set(dash) == {
            "total", "intake", "clarification", "interview", "offer", "hired",
            "rejected", "pooled", "readyToDecide", "openJobs",
        }

        neighbors = client.get(f"/terminal/candidates/{sofia['id']}/neighbors").json()
        assert "prevId" in neighbors and "nextId" in neighbors

        events = client.get(f"/terminal/candidates/{sofia['id']}/events").json()
        _clean(events)
        kinds = {event["eventType"] for event in events}
        assert "case.created" in kinds and "plan.published" in kinds
        assert events[0]["actorType"] in {"human", "system", "agent"}

        blocked = client.post(f"/terminal/candidates/{sofia['id']}/reload")
        assert blocked.status_code == 409 and "error" in blocked.json()

        created = client.post(
            f"/terminal/candidates/{sofia['id']}/call",
            json={"allowFallback": True, "providerPreference": "auto"},
        )
        assert created.status_code == 200, created.text
        call = created.json()
        _clean(call)
        assert call["provider"] == "text"
        assert call["status"] == "waiting"
        assert "/call/" in call["candidateCallUrl"]
        assert call["planProgress"]["total"] >= 1
        assert call["planProgress"]["current"] == 0
        assert call["candidateConnected"] is False
        polled = client.get(f"/terminal/calls/{call['callId']}")
        assert polled.status_code == 200
        assert polled.json()["callId"] == call["callId"]
        again = client.get(f"/terminal/candidates/{sofia['id']}").json()
        assert again["status"] == "CALL_READY"
        assert again["activeCallId"] == call["callId"]


def test_profile_decision_notes_and_later_modules():
    with TestClient(app) as client:
        seed(reset=True)
        sofia = next(row for row in client.get("/terminal/candidates").json() if row["slug"] == "sofia_marin")
        call = client.post(f"/terminal/candidates/{sofia['id']}/call", json={}).json()
        with Session(engine) as session:
            cand = session.get(Candidate, int(sofia["id"]))
            cand.status = "PROFILE_READY"
            session.add(EnrichedProfileRow(
                candidate_id=cand.id,
                call_id=int(call["callId"]),
                profile_json=fixtures.load("profile", "sofia_marin"),
            ))
            stored = session.get(Call, int(call["callId"]))
            stored.status = "ENDED"
            stored.end_reason = "completed"
            stored.transcript_json = fixtures.load("transcript", "sofia_marin")
            session.add_all([cand, stored])
            session.commit()

        detail = client.get(f"/terminal/candidates/{sofia['id']}").json()
        _clean(detail)
        assert detail["status"] == "PROFILE_READY"
        assert detail["profile"]["source"] == "rules"
        assert detail["profile"]["logistics"]["earliestStartDate"] == "2027-02-01"
        assert detail["differsFromCv"] is True
        assert detail["germanSegmentInCall"] is True
        assert detail["profile"]["differencesFromCv"]
        assert detail["profile"]["differencesFromCv"][0]["quoteTurnId"]
        assert detail["transcript"]
        assert detail["hasCv"] is True
        quote = detail["profile"]["requirements"][0]["quotes"][0]
        assert quote["turnId"] and "text" in quote
        assert "visualEvidence" not in detail["profile"]

        ready = client.get("/terminal/dashboard").json()
        assert ready["readyToDecide"] == 1

        blocked = client.post(f"/terminal/candidates/{sofia['id']}/decide", json={"decision": "invite", "reasonCodes": []})
        assert blocked.status_code == 409

        invited = client.post(
            f"/terminal/candidates/{sofia['id']}/decide",
            json={
                "decision": "invite",
                "reasonCodes": ["facts_cleared"],
                "overrideOpenPoints": True,
                "overrideReason": "HR hat die offenen Punkte gelesen.",
                "note": "Weiter zum Gespräch",
                "sendCommunication": False,
            },
        )
        assert invited.status_code == 200, invited.text
        body = invited.json()
        assert body["status"] == "INVITED"
        assert body["decision"] == "invite"
        record = body["decisionRecord"]
        assert record["decidedBy"] == "HR"
        assert record["reasonCodes"] == ["facts_cleared"]
        assert record["overrideOpenPoints"] is True
        assert record["overrideReason"]
        assert record["profileVersionAtDecision"].startswith("p")
        assert record["decidedAt"]

        note = client.post(f"/terminal/candidates/{sofia['id']}/notes", json={"body": "Rückfrage zur Startzeit"})
        assert note.status_code == 200
        assert note.json()["authorId"] == "HR"
        assert client.get(f"/terminal/candidates/{sofia['id']}/notes").json()[0]["body"].startswith("Rückfrage")

        ack = client.post(f"/terminal/candidates/{sofia['id']}/ack-open-points")
        assert ack.status_code == 200
        assert ack.json()["actorId"] == "HR" and ack.json()["acknowledgedAt"]

        interview = client.post(
            f"/terminal/candidates/{sofia['id']}/interviews",
            json={"scheduledAt": "2026-12-22T10:00", "location": "Wien"},
        )
        assert interview.status_code == 200, interview.text
        assert client.get(f"/terminal/candidates/{sofia['id']}").json()["status"] == "INTERVIEW_SCHEDULED"
        done = client.patch(
            f"/terminal/candidates/{sofia['id']}/interviews",
            json={"interviewId": interview.json()["id"], "outcome": "proceed", "notes": "Weiter"},
        )
        assert done.status_code == 200
        assert done.json()["outcome"] == "proceed"
        assert client.get(f"/terminal/candidates/{sofia['id']}").json()["status"] == "OFFER_DRAFT"
        offer = client.get(f"/terminal/candidates/{sofia['id']}/offer").json()
        assert offer["status"] == "draft"
        sent = client.post(f"/terminal/candidates/{sofia['id']}/offer", json={"action": "send"})
        assert sent.status_code == 200, sent.text
        assert sent.json()["offer"]["status"] == "sent"
        assert sent.json()["candidate"]["status"] == "OFFER_SENT"
        hired = client.post(f"/terminal/candidates/{sofia['id']}/offer", json={"action": "hire"})
        assert hired.json()["candidate"]["status"] == "HIRED"

        kinds = {event["eventType"] for event in client.get(f"/terminal/candidates/{sofia['id']}/events").json()}
        assert {"decision.recorded", "note.added", "open_points.acknowledged", "interview.scheduled",
                "interview.completed", "offer.updated", "hire.completed", "call.session_created"} <= kinds

        messages = client.get(f"/terminal/candidates/{sofia['id']}/messages").json()
        assert messages and messages[0]["status"] == "sent_stub"
        invites = [m for m in messages if m["templateId"] == "call_invite"]
        assert invites and "/call/" in invites[0]["body"] and "nur Audio" in invites[0]["body"]
        assert all(item["templateId"] in {"offer_sent", "call_invite"} for item in messages)


def test_intake_pool_messages_and_filters_facts():
    with TestClient(app) as client:
        seed(reset=True)
        job_id = client.get("/terminal/jobs").json()[0]["id"]
        first = client.post("/terminal/intake", json={
            "fullName": "Nora Klein",
            "email": "nora@example.com",
            "jobId": job_id,
            "source": "Direct apply",
            "incomplete": True,
        })
        assert first.status_code == 201, first.text
        assert first.json()["status"] == "INCOMPLETE"
        done = client.post(f"/terminal/candidates/{first.json()['id']}/complete")
        assert done.json()["status"] == "NEW"
        held = client.post(f"/terminal/candidates/{first.json()['id']}/hold")
        assert held.json()["status"] == "ON_HOLD"

        dup = client.post("/terminal/intake", json={
            "fullName": "Nora Klein",
            "email": "other@example.com",
            "jobId": job_id,
            "source": "Agency",
        })
        assert dup.status_code == 201
        assert dup.json()["duplicateClusterId"]

        protected = client.post("/terminal/intake", json={
            "fullName": "Family Test",
            "email": "family@example.com",
            "jobId": job_id,
            "source": "Direct apply",
        })
        assert protected.status_code == 201
        refused = client.post(
            f"/terminal/candidates/{protected.json()['id']}/messages",
            json={"templateId": "invite_interview"},
        )
        assert refused.status_code == 400
        assert "geschützte" in refused.json()["error"]
        assert client.get(f"/terminal/candidates/{protected.json()['id']}/messages").json() == []

        safe = client.post(
            f"/terminal/candidates/{dup.json()['id']}/messages",
            json={"templateId": "reject_screening"},
        )
        assert safe.status_code == 200, safe.text
        assert safe.json()["status"] == "sent_stub"
        assert "Family" not in safe.json()["body"]

        # Pool path on a profile-ready candidate.
        marek = next(row for row in client.get("/terminal/candidates").json() if row["slug"] == "marek_novak")
        with Session(engine) as session:
            cand = session.get(Candidate, int(marek["id"]))
            cand.status = "PROFILE_READY"
            call = Call(candidate_id=cand.id, plan_id=1, token="tok-marek-test", provider="text", status="ENDED")
            session.add(call)
            session.flush()
            session.add(EnrichedProfileRow(
                candidate_id=cand.id,
                call_id=call.id,
                profile_json={"requirements": [], "open_points": [], "differences_from_cv": [], "logistics": {},
                              "gaps_clarified": []},
            ))
            session.add(cand)
            session.commit()
        pooled = client.post(
            f"/terminal/candidates/{marek['id']}/decide",
            json={"decision": "pool", "reasonCodes": ["review_later"], "sendCommunication": False},
        )
        assert pooled.status_code == 200, pooled.text
        assert pooled.json()["status"] == "POOLED"
        assert pooled.json()["decisionRecord"]["reasonCodes"] == ["review_later"]
        missing = client.post(
            f"/terminal/candidates/{marek['id']}/decide",
            json={"decision": "pool", "reasonCodes": []},
        )
        # Already decided, so the profile is no longer the ready state.
        assert missing.status_code == 409


def test_acknowledged_open_points_allow_invite_without_extra_reason():
    """UI flow: HR clicks 'Als gelesen bestätigen', then 'Einladen' without typing an override reason."""
    with TestClient(app) as client:
        seed(reset=True)
        sofia = next(row for row in client.get("/terminal/candidates").json() if row["slug"] == "sofia_marin")
        call = client.post(f"/terminal/candidates/{sofia['id']}/call", json={}).json()
        with Session(engine) as session:
            cand = session.get(Candidate, int(sofia["id"]))
            cand.status = "PROFILE_READY"
            session.add(EnrichedProfileRow(candidate_id=cand.id, call_id=int(call["callId"]),
                                           profile_json=fixtures.load("profile", "sofia_marin")))
            stored = session.get(Call, int(call["callId"]))
            stored.status, stored.end_reason = "ENDED", "completed"
            stored.transcript_json = fixtures.load("transcript", "sofia_marin")
            session.add_all([cand, stored])
            session.commit()
        assert client.post(f"/terminal/candidates/{sofia['id']}/ack-open-points").status_code == 200
        invited = client.post(f"/terminal/candidates/{sofia['id']}/decide",
                              json={"decision": "invite", "reasonCodes": ["proceed_interview"],
                                    "overrideOpenPoints": True})
        assert invited.status_code == 200, invited.text
        record = invited.json()["decisionRecord"]
        assert invited.json()["status"] == "INVITED"
        assert record["overrideReason"] == "Offene Punkte von HR gelesen und bestätigt"
