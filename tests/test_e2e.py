"""End-to-end in mock mode: seed -> call over websocket (scripted interviewer) -> profile."""
import time

from fastapi.testclient import TestClient

from backend.app.agents import fixtures
from backend.app.main import app
from seed.seed import main as seed


def test_full_call_sofia():
    with TestClient(app) as client:
        seed(reset=True)
        cands = client.get("/jobs/1/candidates").json()
        sofia = next(c for c in cands if c["name"] == "Sofia Marin")
        link = client.post(f"/candidates/{sofia['id']}/calls").json()["link"]
        token = link.rsplit("/", 1)[-1]
        assert client.get(f"/call/{token}").status_code == 200
        assert client.get(f"/call/{token}/info").json()["company"] == "Praterwerk GmbH"

        answers = [t["text"] for t in fixtures.load("transcript", "sofia_marin") if t["speaker"] == "candidate"]
        events = []
        with client.websocket_connect(f"/ws/call/{token}") as ws:
            ws.send_json({"type": "start"})
            events.append(ws.receive_json())  # opening
            for text in answers:
                ws.send_json({"type": "candidate_text", "text": text})
                while True:
                    ev = ws.receive_json()
                    events.append(ev)
                    if ev["type"] in ("agent_text", "ended"):
                        break
                if events[-1]["type"] == "ended":
                    break
            if events[-1]["type"] != "ended":
                events.append(ws.receive_json())

        types = [e["type"] for e in events]
        assert "switch_language" in types
        assert types[-1] == "ended" and events[-1]["reason"] == "completed"

        for _ in range(50):
            detail = client.get(f"/candidates/{sofia['id']}").json()
            if detail["candidate"]["status"] == "PROFILE_READY":
                break
            time.sleep(0.1)
        assert detail["candidate"]["status"] == "PROFILE_READY"
        assert detail["profile"]["differences_from_cv"]
        assert len([a for a in detail["answers"] if a["kind"] == "answer"]) == 8
        logistics_rows = [a for a in detail["answers"] if a["kind"] == "logistics"]
        assert len(logistics_rows) == 1
        stored = logistics_rows[0]["extra_json"]
        assert stored["earliest_start_text"] == "I have one month notice, so I could start on the first of February."
        assert stored["earliest_start_date"] is None
        assert stored["hours_per_week"] is None
        transcript = detail["calls"][0]["transcript_json"]
        assert transcript[0]["speaker"] == "agent" and any(t["lang"] == "de" for t in transcript)

        profile = detail["profile"]
        r6 = next(r for r in profile["requirements"] if r["requirement_id"] == "R6")
        assert r6["status"] == "clarified"
        assert any(g["gap_id"] == "G1" for g in profile["gaps_clarified"])
        assert any(d["topic"] == "I1" for d in profile["differences_from_cv"])
        assert profile["logistics"]["earliest_start_date"] == "2027-02-01"
        assert (detail.get("guardrail_report") or {}).get("evaluative_language") == []

        flags = next(c for c in client.get("/jobs/1/candidates").json() if c["id"] == sofia["id"])
        assert flags["has_cv_differences"] and flags["german_segment_in_call"]

        r = client.post(f"/candidates/{sofia['id']}/decision", data={"action": "invite"})
        assert r.status_code == 200
        assert client.get(f"/candidates/{sofia['id']}").json()["candidate"]["status"] == "HR_DECIDED"
