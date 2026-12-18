"""CV highlight during the call, closing summary, updated CV with shaded additions, wrong-CV protection."""
import pymupdf
from fastapi.testclient import TestClient
from sqlmodel import Session

from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Candidate
from seed.seed import main as seed

ANSWERS = [
    "yes",
    "I took a career break and did the Python online course.",
    "I also freelanced for a music festival in 2020, so about 4 years in total.",
    "I analysed ticket sales data with pandas.",
    "Ich verwende Pivot-Tabellen und SVERWEIS.",
    "Nein, mit einem CRM habe ich noch nicht gearbeitet.",
    "I write documentation in English.",
    "From February 2027.",
    "Yes, that works.",
]


def _sofia(client: TestClient) -> int:
    return next(c["id"] for c in client.get("/jobs/1/candidates").json() if c["name"] == "Sofia Marin")


def _run_call(client: TestClient, token: str) -> list[dict]:
    events, i = [], 0
    with client.websocket_connect(f"/ws/call/{token}") as ws:
        ws.send_json({"type": "start"})
        while True:
            ev = ws.receive_json()
            events.append(ev)
            if ev["type"] == "ended":
                return events
            if ev["type"] == "agent_text" and i < len(ANSWERS):
                ws.send_json({"type": "candidate_text", "text": ANSWERS[i]})
                i += 1


def test_highlight_before_each_question_and_summary_and_updated_cv():
    with TestClient(app) as client:
        seed(reset=True)
        cid = _sofia(client)
        token = client.post(f"/candidates/{cid}/calls").json()["link"].rsplit("/", 1)[-1]
        assert client.get(f"/call/{token}/cv.pdf").status_code == 200
        assert client.get(f"/call/{token}/cv_updated.pdf").status_code == 404  # not before the call

        events = _run_call(client, token)
        highlights = {e["question_id"]: e for e in events if e["type"] == "highlight"}
        # a highlight comes right before the question it belongs to
        for n, e in enumerate(events):
            if e["type"] == "highlight" and e["question_id"].startswith("Q"):
                nxt = next(x for x in events[n + 1:] if x["type"] == "agent_text")
                assert e["question"] in nxt["text"]
        gap = highlights["Q1"]
        assert gap["kind"] == "gap" and gap["label"] == "Gap: 01/2024 \u2013 10/2024" and len(gap["groups"]) == 2
        assert highlights["Q2"]["groups"][0] == ["4 years of social media experience"]
        assert highlights["Q5"]["groups"] == [] and highlights["Q5"]["note"]  # CRM is not in the CV
        assert highlights["L1"]["groups"] == []  # logistics clears the highlight

        summary = next(e for e in events if e["type"] == "summary")
        assert [i["question_id"] for i in summary["items"]][:6] == ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6"]
        assert summary["items"][0]["answer"] == ANSWERS[1]

        res = client.get(f"/call/{token}/cv_updated.pdf")
        assert res.status_code == 200
        with pymupdf.open(stream=res.content, filetype="pdf") as doc:
            text = " ".join(p.get_text() for p in doc)
        assert "Sofia Marin" in text and "Junior Social Media Manager" in text  # original kept
        assert ANSWERS[1] in text.replace("\n", " ") and "Added in the call" in text
        assert client.get(f"/candidates/{cid}/cv_updated.pdf").status_code == 200


def test_wrong_cv_is_never_served():
    with TestClient(app) as client:
        seed(reset=True)
        cid = _sofia(client)
        token = client.post(f"/candidates/{cid}/calls").json()["link"].rsplit("/", 1)[-1]
        with Session(engine) as s:
            cand = s.get(Candidate, cid)
            other = next(c for c in [s.get(Candidate, i) for i in (1, 2, 3)] if c.id != cid)
            cand.cv_pdf_path = other.cv_pdf_path
            s.add(cand)
            s.commit()
        assert client.get(f"/call/{token}/cv.pdf").status_code == 409
