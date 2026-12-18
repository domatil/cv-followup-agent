"""End-to-end in mock mode: seed -> call over websocket (scripted interviewer) -> profile."""
import base64
import time

from fastapi.testclient import TestClient

from backend.app.agents import fixtures
from backend.app.main import app
from seed.seed import main as seed

# 1x1 white jpeg
PIXEL = "data:image/jpeg;base64," + base64.b64encode(bytes.fromhex(
    "ffd8ffe000104a46494600010100000100010000ffdb004300080606070605080707070909080a0c140d0c0b0b0c1912130f141d1a1f1e"
    "1d1a1c1c20242e2720222c231c1c2837292c30313434341f27393d38323c2e333432ffc0000b080001000101011100ffc4001f00000105"
    "01010101010100000000000000000102030405060708090a0bffc400b5100002010303020403050504040000017d01020300041105122131"
    "410613516107227114328191a1082342b1c11552d1f02433627282090a161718191a25262728292a3435363738393a434445464748494a53"
    "5455565758595a636465666768696a737475767778797a838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8"
    "b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffda0008010100003f00fbd3ffd9"
)).decode()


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
                    if ev["type"] == "request_screen_share":
                        continue
                    if ev["type"] in ("agent_text", "ended"):
                        break
                if any(e["type"] == "request_screen_share" for e in events) and not any(
                        e["type"] == "screen_received" for e in events):
                    ws.send_json({"type": "screen_snapshot", "question_id": "Q3", "image": PIXEL})
                    events.append(ws.receive_json())
                if events[-1]["type"] == "ended":
                    break
            if events[-1]["type"] != "ended":
                events.append(ws.receive_json())

        types = [e["type"] for e in events]
        assert "switch_language" in types and "request_screen_share" in types and "screen_received" in types
        assert types[-1] == "ended" and events[-1]["reason"] == "completed"

        for _ in range(50):
            detail = client.get(f"/candidates/{sofia['id']}").json()
            if detail["candidate"]["status"] == "PROFILE_READY":
                break
            time.sleep(0.1)
        assert detail["candidate"]["status"] == "PROFILE_READY"
        assert detail["profile"]["differences_from_cv"]
        assert len([a for a in detail["answers"] if a["kind"] == "answer"]) == 8
        assert any(a["kind"] == "visual_evidence" and a["snapshot_url"] for a in detail["answers"])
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
