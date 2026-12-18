"""Regression tests for the review findings of 18.12.2026.

1. Job parsing reads the posting instead of always returning the demo job.
2. "I do not consent" ends the call; nothing is asked or saved.
3. A quote must be verbatim in one candidate turn; "Yes" never proves a longer statement.
4. A CV that names Sofia Marin as a reference is not parsed as Sofia Marin.
5. Declining consent leaves no running call on the dashboard.
6. Moving someone to the talent pool stores a pool notice, not a rejection.
"""
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from backend.app.agents import cv_parser, fixtures, guardrails, job_parser, planner
from backend.app.config import ROOT
from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Call, Candidate, EnrichedProfileRow
from backend.app.schemas.profile import Quote
from backend.app.schemas.voice import TranscriptTurn
from backend.app.voice.text_provider import consent_answer
from seed.seed import main as seed

CHEF = """# Sous Chef (m/w/d)

**Gasthaus Lindenhof GmbH**, Krems
Vollzeit, 40 Stunden/Woche, vor Ort
Start: 03/2027

## Deine Aufgaben
- Mise en place und Postenführung in der Küche
- Planung der Wochenkarte mit dem Küchenchef

## Das bringst du mit
- Abgeschlossene Lehre als Koch oder Köchin
- Mindestens 3 Jahre Erfahrung in der gehobenen Gastronomie
- HACCP-Schulung
- Deutsch auf Niveau B1

## Von Vorteil
- Erfahrung mit regionaler und saisonaler Küche
"""

NETWORK = """Network Engineer (f/m/x)
Company: Danubit Systems AG
Location: Linz, hybrid
Full-time, 38.5 hours per week

Requirements:
- 2+ years of experience operating Cisco or Juniper networks
- CCNA certification
- Solid knowledge of BGP, OSPF and VLAN design
- English at level C1

Nice to have:
- Python scripting for network automation
"""


def test_job_parsing_reads_the_posting():
    chef = job_parser.parse_job(CHEF)
    net = job_parser.parse_job(NETWORK)
    assert chef.title == "Sous Chef (m/w/d)"
    assert net.title == "Network Engineer (f/m/x)"
    assert chef.company == "Gasthaus Lindenhof GmbH" and net.company == "Danubit Systems AG"
    assert chef.title != net.title
    chef_texts = [r.text for r in chef.requirements]
    net_texts = [r.text for r in net.requirements]
    assert set(chef_texts).isdisjoint(net_texts)
    assert any("HACCP" in t for t in chef_texts)
    assert any("CCNA" in t for t in net_texts)
    assert not any("Marketing" in t or "Excel" in t for t in chef_texts + net_texts)
    assert [r.type for r in chef.requirements].count("nice") == 1
    assert next(r for r in net.requirements if "CCNA" in r.text).category == "certification"
    assert chef.logistics.hours_per_week == 40 and chef.logistics.work_format == "onsite"
    assert chef.logistics.start_date == "2027-03"
    assert net.logistics.work_format == "hybrid" and net.location.startswith("Linz")
    assert {lang.language for lang in chef.logistics.required_languages} == {"de"}
    assert {lang.language for lang in net.logistics.required_languages} == {"en"}


def test_demo_posting_still_uses_the_precomputed_job():
    demo = job_parser.parse_job((ROOT / "seed" / "job_posting.md").read_text(encoding="utf-8"))
    assert demo.model_dump() == fixtures.load("job_parsed")
    changed = (ROOT / "seed" / "job_posting.md").read_text(encoding="utf-8").replace(
        "Junior Marketing & Operations Associate", "Senior Data Engineer")
    assert job_parser.parse_job(changed).title.startswith("Senior Data Engineer")


def test_consent_answers():
    for text in ["No", "no.", "I do not consent", "I don't consent to that", "I don't agree", "Not okay",
                 "Nein", "Ich stimme nicht zu", "Nein danke", "I'd rather not", "No, I do not want this"]:
        assert consent_answer(text) == "no", text
    for text in ["Yes", "Yes, that's fine", "Sure", "Okay", "Ja, passt", "No problem", "Kein Problem, gerne"]:
        assert consent_answer(text) == "yes", text
    assert consent_answer("Hmm, what do you mean?") == "unclear"
    assert consent_answer("I am not sure") == "unclear"


def _seeded_call(client: TestClient, slug: str) -> tuple[dict, str]:
    seed(reset=True)
    cand = next(row for row in client.get("/terminal/candidates").json() if row["slug"] == slug)
    call = client.post(f"/terminal/candidates/{cand['id']}/call", json={"providerPreference": "text"}).json()
    return cand, call["candidateCallUrl"].rsplit("/", 1)[-1]


def _talk(client: TestClient, token: str, answers: list[str]) -> list[dict]:
    events: list[dict] = []
    with client.websocket_connect(f"/ws/call/{token}") as ws:
        ws.send_json({"type": "start"})
        events.append(ws.receive_json())
        for text in answers:
            ws.send_json({"type": "candidate_text", "text": text})
            while True:
                ev = ws.receive_json()
                events.append(ev)
                if ev["type"] in ("agent_text", "ended"):
                    break
            if events[-1]["type"] == "ended":
                return events
        ws.send_json({"type": "hangup"})
        while events[-1]["type"] != "ended":
            events.append(ws.receive_json())
    return events


def test_declined_consent_ends_the_call_and_clears_the_active_call():
    with TestClient(app) as client:
        for answer in ["I do not consent", "No"]:
            cand, token = _seeded_call(client, "marek_novak")
            events = _talk(client, token, [answer, "I worked at Radlbote for two years."])
            assert events[-1] == {"type": "ended", "reason": "no_consent"}
            agent_lines = [e["text"] for e in events if e["type"] == "agent_text"]
            assert len(agent_lines) == 2  # opening + goodbye, no plan question
            with Session(engine) as session:
                call = session.exec(select(Call).where(Call.candidate_id == int(cand["id"]))).first()
                assert call.end_reason == "no_consent" and call.status == "ENDED"
                call_id = call.id
            detail = client.get(f"/terminal/candidates/{cand['id']}").json()
            assert detail["status"] == "ON_HOLD", answer
            assert detail["activeCallId"] is None
            assert detail.get("profile") is None
            assert client.get(f"/terminal/calls/{call_id}").json()["status"] == "no_consent"
            assert not any(row.get("activeCallId") for row in client.get("/terminal/candidates").json()
                           if row["id"] == cand["id"])


def test_unclear_consent_is_asked_again_then_ends():
    with TestClient(app) as client:
        _cand, token = _seeded_call(client, "marek_novak")
        events = _talk(client, token, ["What is this about?", "I am not sure."])
        agent_lines = [e["text"] for e in events if e["type"] == "agent_text"]
        assert "yes or no" in agent_lines[1]
        assert events[-1]["reason"] == "no_consent"


def test_yes_does_not_verify_a_longer_quote():
    turns = [TranscriptTurn(turn_id="T2", speaker="candidate", text="Yes"),
             TranscriptTurn(turn_id="T4", speaker="candidate", text="I used SQL for about one year at Radlbote.")]
    assert not guardrails.quote_in_turn("Yes, I have five years of SQL experience", "Yes")
    assert not guardrails.quote_in_turn("I have five years of SQL experience", "Yes")
    assert guardrails.quote_in_turn("used SQL for about one year", turns[1].text)
    assert guardrails.quote_in_turn("i used sql, for about one year", turns[1].text)
    assert guardrails._match_quote(Quote(text="I have five years of SQL experience", turn_id="T2"), turns) is None
    assert guardrails._match_quote(Quote(text="I used SQL for about one year", turn_id="T2"), turns).turn_id == "T4"


def test_cv_naming_sofia_as_reference_is_not_sofia():
    text = """Jonas Brandl
Graz | jonas.brandl@example.com | +43 660 1112233

Work experience
Event Assistant, Murinsel Events GmbH, Graz
03/2022 - present
- Ticketing and guest lists

Languages
German: native
English: B2

References
Sofia Marin, Junior Social Media Manager, Donaustadt Events GmbH, sofia.marin@example.com
"""
    assert fixtures.key_for_text("cv", text) is None
    cv = cv_parser.parse_cv(text)
    assert cv.candidate.full_name != "Sofia Marin"
    job = job_parser.parse_job((ROOT / "seed" / "job_posting.md").read_text(encoding="utf-8"))
    assert planner.plan_interview(job, cv, "Praterwerk GmbH").prepared_by != "grok_build"


def test_real_sofia_cv_still_matches_its_fixture():
    from backend.app.services.pdf import bytes_to_text

    text = bytes_to_text((ROOT / "seed" / "cvs" / "sofia_marin.pdf").read_bytes())
    assert fixtures.key_for_text("cv", text) == "sofia_marin"


def test_pool_decision_stores_a_pool_notice_not_a_rejection():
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
        pooled = client.post(f"/terminal/candidates/{sofia['id']}/decide",
                             json={"decision": "pool", "reasonCodes": ["timing"], "overrideOpenPoints": True})
        assert pooled.status_code == 200, pooled.text
        assert pooled.json()["status"] == "POOLED"
        messages = client.get(f"/terminal/candidates/{sofia['id']}/messages").json()
        templates = [m["templateId"] for m in messages]
        assert "pool_notice" in templates and "reject_screening" not in templates
        notice = next(m for m in messages if m["templateId"] == "pool_notice")
        assert "Talentpool" in notice["body"] and "nicht weiter" not in notice["body"]
