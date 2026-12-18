"""The fictional demo desk: size, stages, guardrails and quotes."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CHECK = r"""
import json
from sqlmodel import Session, select
from backend.app.db import engine
from backend.app.models import Call, Candidate, Decision, EnrichedProfileRow, InterviewPlanRow, Job
from backend.app.services.terminal_view import candidate_out, public_status
from backend.app.schemas.profile import EnrichedProfile
from backend.app.agents import guardrails
out = {"empty": [], "jobs": 0, "candidates": 0, "stages": [], "plan_over": [], "quote_missing": [], "evaluative": [], "protected": []}
with Session(engine) as s:
    out["jobs"] = len(s.exec(select(Job)).all())
    for c in s.exec(select(Candidate)).all():
        out["candidates"] += 1
        prof = s.exec(select(EnrichedProfileRow).where(EnrichedProfileRow.candidate_id == c.id)).first()
        dec = s.exec(select(Decision).where(Decision.candidate_id == c.id)).first()
        out["stages"].append(public_status(c, bool(prof), dec))
        view = candidate_out(s, c)
        st = view["status"]
        if st == "INCOMPLETE":
            pass  # no CV by definition; the page shows the next step
        elif st == "NEW":
            if not view["hasCv"]:
                out["empty"].append(f"{c.name}: NEW without CV file")
        else:
            a = view.get("cvAnalysis") or {}
            if not a.get("experience"):
                out["empty"].append(f"{c.name}: no CV analysis")
            if not view["planQuestions"]:
                out["empty"].append(f"{c.name}: no planned questions")
            if not view["requirementCoverage"]:
                out["empty"].append(f"{c.name}: no requirement coverage")
            if not view["highlights"]:
                out["empty"].append(f"{c.name}: no highlights")
            if view.get("profile") and not any(r.get("facts") or r.get("quotes") for r in view["profile"]["requirements"]):
                out["empty"].append(f"{c.name}: profile without facts")
        plan = s.exec(select(InterviewPlanRow).where(InterviewPlanRow.candidate_id == c.id)).first()
        if plan and sum(q["max_seconds"] for q in plan.plan_json["questions"]) > 300:
            out["plan_over"].append(c.name)
        if prof:
            call = s.get(Call, prof.call_id)
            said = " ".join(t["text"] for t in call.transcript_json if t["speaker"] == "candidate")
            p = prof.profile_json
            for r in p["requirements"]:
                for q in r.get("quotes", []):
                    if q["text"] not in said:
                        out["quote_missing"].append(c.name)
            if guardrails.evaluative_language(EnrichedProfile.model_validate(p)):
                out["evaluative"].append(c.name)
            for t in call.transcript_json:
                if guardrails.protected_topic_hits(t["text"]):
                    out["protected"].append(c.name)
print("RESULT" + json.dumps(out))
"""


def _run(tmp_path, *args):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp_path / 'demo.db'}", "LLM_MODE": "precomputed",
           "LANGFUSE_PUBLIC_KEY": "", "LANGFUSE_SECRET_KEY": ""}
    subprocess.run([sys.executable, "-m", "seed.seed", "--reset", *args], cwd=ROOT, env=env, check=True,
                   capture_output=True)
    res = subprocess.run([sys.executable, "-c", CHECK], cwd=ROOT, env=env, check=True, capture_output=True, text=True)
    line = next(l for l in res.stdout.splitlines() if l.startswith("RESULT"))
    return json.loads(line[len("RESULT"):])


def test_demo_desk_is_large_and_covers_every_stage(tmp_path):
    out = _run(tmp_path)
    assert out["jobs"] == 3
    assert out["candidates"] >= 35
    expected = {"INCOMPLETE", "ON_HOLD", "PLANNED", "CALL_READY", "PROFILE_READY", "INVITED", "REJECTED",
                "POOLED", "INTERVIEW_SCHEDULED", "INTERVIEW_DONE", "OFFER_DRAFT", "OFFER_SENT", "OFFER_ACCEPTED",
                "OFFER_DECLINED", "HIRED", "WITHDRAWN"}
    assert expected <= set(out["stages"])
    assert out["plan_over"] == []
    assert out["empty"] == [], out["empty"]
    assert "NEW" not in out["stages"], "the intake agent must analyse every application with a CV"
    assert out["quote_missing"] == []
    assert out["evaluative"] == []
    assert out["protected"] == []


def test_minimal_seed_keeps_only_the_original_three(tmp_path):
    out = _run(tmp_path, "--minimal")
    assert out["jobs"] == 1
    assert out["candidates"] == 3


def test_demo_specs_have_no_protected_topics_or_scores():
    from seed import demo
    from seed.demo_people import PEOPLE

    assert demo.check_texts() == []
    text = json.dumps(PEOPLE, ensure_ascii=False).lower()
    for word in ("score", "rating", "ranking", " fit ", "birth", "married", "children", "religion", "nationality"):
        assert word not in text
    emails_ok = all("@" not in json.dumps(p) or "example.com" in json.dumps(p) for p in PEOPLE)
    assert emails_ok


def test_no_call_without_cv_analysis_or_questions():
    from types import SimpleNamespace as NS

    from backend.app.services.pipeline import call_blocker

    cv = {"experience": [{"id": "E1"}]}
    assert "no CV analysis" in call_blocker(NS(cv_json=None), NS(plan_json={"questions": [{"id": "Q1"}]}))
    assert "no plan" in call_blocker(NS(cv_json=cv), None)
    assert "no clarification questions" in call_blocker(NS(cv_json=cv), NS(plan_json={"questions": []}))
    assert call_blocker(NS(cv_json=cv), NS(plan_json={"questions": [{"id": "Q1"}]})) is None
