from datetime import date

from backend.app.agents import cv_parser, fixtures, guardrails, job_parser, planner, profile_builder
from backend.app.schemas.cv import CVExtraction
from backend.app.schemas.profile import EnrichedProfile
from backend.app.schemas.voice import TranscriptTurn
from backend.app.services.dates import find_gaps
from backend.app.services.pdf import pdf_to_text
from backend.app.config import ROOT


def test_gap_detection_sofia():
    cv = CVExtraction.model_validate(fixtures.load("cv", "sofia_marin"))
    gaps = find_gaps(cv, today=date(2026, 12, 18))
    assert [(g.start, g.end, g.months) for g in gaps] == [("2024-01", "2024-10", 10)]


def test_no_gaps_lena():
    cv = CVExtraction.model_validate(fixtures.load("cv", "lena_hofbauer"))
    assert find_gaps(cv, today=date(2026, 12, 18)) == []


def test_mock_pipeline_from_pdf():
    job = job_parser.parse_job((ROOT / "seed" / "job_posting.md").read_text())
    for slug in ["lena_hofbauer", "marek_novak", "sofia_marin"]:
        cv = cv_parser.parse_cv(pdf_to_text(ROOT / "seed" / "cvs" / f"{slug}.pdf"))
        assert fixtures.slugify(cv.candidate.full_name) == slug
        plan = planner.plan_interview(job, cv, "Praterwerk GmbH")
        assert plan.questions and plan.removed_by_guardrail == []
        assert sum(q.show_request is not None for q in plan.questions) <= 1
        assert sum(q.max_seconds for q in plan.questions) <= 300


def test_protected_topics():
    assert guardrails.protected_topic_hits("Do you have children?")
    assert guardrails.protected_topic_hits("Sind Sie verheiratet?")
    assert guardrails.protected_topic_hits("How old are you?")
    assert not guardrails.protected_topic_hits("Are you familiar with HubSpot?")
    assert not guardrails.protected_topic_hits("How do you manage delivery partners?")


def test_profile_quotes_verified():
    turns = [TranscriptTurn(**t) for t in fixtures.load("transcript", "sofia_marin")]
    profile = EnrichedProfile.model_validate(fixtures.load("profile", "sofia_marin"))
    _, dropped = guardrails.verify_quotes(profile, turns)
    assert dropped == []
    assert guardrails.evaluative_language(profile) == []


def test_fake_quote_dropped():
    turns = [TranscriptTurn(**t) for t in fixtures.load("transcript", "sofia_marin")]
    profile = EnrichedProfile.model_validate(fixtures.load("profile", "sofia_marin"))
    profile.requirements[0].quotes.append({"text": "I am a world class SQL expert", "turn_id": "T4"})
    profile = EnrichedProfile.model_validate(profile.model_dump())
    _, dropped = guardrails.verify_quotes(profile, turns)
    assert len(dropped) == 1
