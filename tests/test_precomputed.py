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


def test_unknown_pdf_stays_new_until_reload(tmp_path, monkeypatch):
    pdf = _pdf("Alex Berger works in Vienna as a baker.")
    with TestClient(app) as client:
        seed(reset=True)
        res = client.post("/jobs/1/candidates", files={"file": ("alex_berger.pdf", pdf, "application/pdf")})
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["status"] == "NEW"
        assert body["name"] == ""
        assert body["hint"].startswith("Needs preprocessing: python -m tools.agent_task cv ")
        assert "alex_berger.pdf" in body["hint"]
        cid = body["id"]

        detail = client.get(f"/candidates/{cid}").json()
        assert detail["candidate"]["status"] == "NEW"
        assert detail["plan"] is None
        assert detail["hint"] == body["hint"]

        missing = client.post(f"/candidates/{cid}/reload")
        assert missing.status_code == 400
        assert "Needs preprocessing" in missing.json()["detail"]

        copied = tmp_path / "fixtures"
        shutil.copytree(fixtures.FIXTURES, copied)
        (copied / "cv").mkdir(exist_ok=True)
        (copied / "plan").mkdir(exist_ok=True)
        (copied / "cv" / "alex_berger.json").write_text(json.dumps({
            "candidate": {"full_name": "Alex Berger", "email": None, "phone": None, "location": "Vienna"},
            "experience": [], "education": [], "skills": [], "languages": [],
            "certifications": [], "vague_claims": [], "inconsistencies": [],
        }), encoding="utf-8")
        (copied / "plan" / "alex_berger.json").write_text(json.dumps({
            "requirement_coverage": [], "questions": [], "language_check": None, "logistics_questions": [],
        }), encoding="utf-8")
        monkeypatch.setattr(fixtures, "FIXTURES", copied)

        reloaded = client.post(f"/candidates/{cid}/reload")
        assert reloaded.status_code == 200, reloaded.text
        assert reloaded.json()["status"] == "PLANNED"
        assert reloaded.json()["name"] == "Alex Berger"
        after = client.get(f"/candidates/{cid}").json()
        assert after["candidate"]["status"] == "PLANNED"
        assert after["plan"]["questions"] == []
        assert after["hint"] is None
