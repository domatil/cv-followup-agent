"""Precomputed mode: unknown CVs stay NEW, reload reads fixtures, tools stay valid."""
import json
import shutil

import pymupdf
from fastapi.testclient import TestClient

from backend.app.agents import fixtures
from backend.app.config import ROOT, Settings
from backend.app.main import app
from seed.seed import main as seed


def _pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def test_llm_mode_aliases():
    for mode in ("precomputed", "mock", "live"):
        settings = Settings(llm_mode=mode)
        assert settings.is_precomputed is True
        assert settings.is_mock is True
    with TestClient(app) as client:
        assert client.get("/health").json()["llm_mode"] == "precomputed"


def test_fixtures_validate():
    from tools.validate import main

    assert main() == 0


def test_agent_task_prints_output_paths(capsys):
    from tools.agent_task import main

    assert main(["agent_task", "job", "seed/job_posting.md"]) == 0
    job_out = capsys.readouterr().out
    assert "fixtures/job_parsed.json" in job_out
    assert "You extract structured hiring requirements" in job_out
    assert '"title": {"type": "string"}' in job_out or '"title"' in job_out

    assert main(["agent_task", "cv", "seed/cvs/sofia_marin.pdf"]) == 0
    cv_out = capsys.readouterr().out
    assert "fixtures/cv/sofia_marin.json" in cv_out
    assert "Sofia Marin" in cv_out
    assert "You extract a structured, fact-only profile" in cv_out

    assert main(["agent_task", "plan", "Sofia Marin"]) == 0
    plan_out = capsys.readouterr().out
    assert "fixtures/plan/sofia_marin.json" in plan_out
    assert "You prepare a personalized" in plan_out
    assert "requirement_coverage" in plan_out


def test_known_pdf_is_planned():
    pdf = (ROOT / "seed" / "cvs" / "sofia_marin.pdf").read_bytes()
    with TestClient(app) as client:
        seed(reset=True)
        res = client.post("/jobs/1/candidates", files={"file": ("sofia_marin.pdf", pdf, "application/pdf")})
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["status"] == "PLANNED"
        assert body["name"] == "Sofia Marin"
        assert "hint" not in body


def _cv_pdf(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 60
    for line in lines:
        page.insert_text((60, y), line)
        y += 16
    data = doc.tobytes()
    doc.close()
    return data


def test_unknown_cv_is_analysed_by_rules_right_away():
    """No Grok Build fixture: the rule-based intake agent analyses the CV and plans questions at once."""
    pdf = _cv_pdf([
        "Alex Berger", "Vienna | alex.berger@example.com | +43 1 555 0101",
        "Date of birth: 01.01.1990 | Nationality: Austrian",
        "Experience", "Marketing Assistant, Prater Events (2021-03 to 2022-06)",
        "Newsletters and event reports in Excel.", "Office Manager, Stadtwerk Kanzlei (2023-03 to present)",
        "Invoices and team calendar.", "Skills", "Excel: Event reports", "Python", "Languages", "de: native", "en: B2",
    ])
    with TestClient(app) as client:
        seed(reset=True)
        res = client.post("/jobs/1/candidates", files={"file": ("alex_berger.pdf", pdf, "application/pdf")})
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["status"] == "PLANNED"
        assert body["name"] == "Alex Berger"
        assert not body.get("hint")
        detail = client.get(f"/candidates/{body['id']}").json()
        plan = detail["plan"]
        assert plan["prepared_by"] == "rules"
        sources = {q["source"] for q in plan["questions"]}
        assert "gap" in sources  # 2022-07 to 2023-02
        assert "vague_claim" in sources  # Python without context
        text = json.dumps({"cv": detail.get("cv") or detail["candidate"].get("cv_json"), "plan": plan}).lower()
        assert "nationality" not in text and "date of birth" not in text and "1990" not in text
        view = client.get(f"/terminal/candidates/{body['id']}").json()
        assert view["analysisSource"] == "rules" and view["callBlocker"] is None


def test_scanned_pdf_without_text_stays_new_with_hint():
    with TestClient(app) as client:
        seed(reset=True)
        doc = pymupdf.open()
        doc.new_page()
        blank = doc.tobytes()
        doc.close()
        res = client.post("/jobs/1/candidates", files={"file": ("scan.pdf", blank, "application/pdf")})
        body = res.json()
        assert body["status"] == "NEW"
        assert "PDF without text" in body["hint"]
