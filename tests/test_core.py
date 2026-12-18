import json
import uuid
from datetime import date

from sqlmodel import Session, select

from backend.app.agents import cv_parser, fixtures, guardrails, job_parser, planner, profile_builder
from backend.app.config import ROOT
from backend.app.db import engine as db_engine
from backend.app.db import init_db
from backend.app.models import Answer, Call, Candidate, InterviewPlanRow, Job
from backend.app.schemas.cv import CVExtraction, CVProfile
from backend.app.schemas.job import JobParsed
from backend.app.schemas.plan import InterviewPlan
from backend.app.schemas.profile import EnrichedProfile
from backend.app.schemas.voice import NoteCvDifferenceArgs, SaveLogisticsArgs, TranscriptTurn, VOICE_TOOLS
from backend.app.services.dates import find_gaps
from backend.app.services.pdf import pdf_to_text
from backend.app.voice.session import CallEngine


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


def test_start_date_parser():
    call = date(2026, 12, 18)
    parse = profile_builder.parse_start_date
    spoken = "I have one month notice, so I could start on the first of February."
    assert parse(spoken, call) == "2027-02-01"
    assert parse("I could start in one month", call) == "2027-01-18"
    assert parse("in einem Monat", call) == "2027-01-18"
    assert parse("in zwei Monaten", call) == "2027-02-18"
    assert parse("sofort", call) == "2026-12-18"
    assert parse("ab sofort", call) == "2026-12-18"
    assert parse("am ersten Februar", call) == "2027-02-01"
    assert parse("im März", call) == "2027-03-01"
    assert parse("15. Januar", call) == "2027-01-15"
    assert parse("15. Januar", date(2026, 1, 10)) == "2026-01-15"
    assert parse("I can start in May", call) == "2027-05-01"
    assert parse("I may start in one month", call) == "2027-01-18"
    assert parse("2027-02-01", call) == "2027-02-01"


def _sofia_inputs():
    job = JobParsed.model_validate(json.loads((ROOT / "fixtures" / "job_parsed.json").read_text()))
    cv = CVProfile.model_validate(fixtures.load("cv", "sofia_marin"))
    raw = fixtures.load("plan", "sofia_marin")
    raw = {**raw, "opening": "Hello", "consent_question": "Is that okay?", "closing": "Goodbye"}
    plan = InterviewPlan.model_validate(raw)
    turns = [TranscriptTurn(**t) for t in fixtures.load("transcript", "sofia_marin")]
    questions = list(plan.questions) + list(plan.logistics_questions)
    candidate = [t for t in turns if t.speaker == "candidate"][1:]
    answers = []
    for question, turn in zip(questions, candidate):
        lang = getattr(question, "language", "en")
        answers.append({"question_id": question.id, "summary": turn.text, "quote": turn.text,
                        "language": lang, "kind": "answer"})
    visual = [{"question_id": "Q3", "description": "Screen shared.", "snapshot_url": "/snapshots/demo.jpg"}]
    return job, cv, plan, answers, visual, turns


def test_profile_rules_sofia():
    job, cv, plan, answers, visual, turns = _sofia_inputs()
    profile, report = profile_builder.build_profile(
        job, cv, plan, answers, visual, turns, date(2026, 12, 18))
    by_id = {r.requirement_id: r for r in profile.requirements}
    assert by_id["R6"].status == "clarified"
    assert by_id["R3"].status == "differs_from_cv"
    assert any(g.gap_id == "G1" for g in profile.gaps_clarified)
    assert any(c.claim_id == "V1" for c in profile.vague_claims_clarified)
    assert [d.topic for d in profile.differences_from_cv] == ["I1"]
    assert profile.differences_from_cv[0].cv_says == cv.inconsistencies[0].description
    assert profile.logistics.earliest_start_date == "2027-02-01"
    assert profile.logistics.languages_used_in_call == ["en", "de"]
    segment = profile.logistics.language_segment
    assert segment and segment.language == "de" and segment.took_place and segment.questions_answered == 2
    assert by_id["R6"].visual_evidence and by_id["R6"].visual_evidence[0].question_id == "Q3"
    assert "R1 was not discussed." in profile.open_points
    assert not any(p.startswith("R5") for p in profile.open_points)
    assert report["dropped_quotes"] == []
    assert report["evaluative_language"] == []


def test_cv_difference_row_replaces_fallback():
    job, cv, plan, answers, visual, turns = _sofia_inputs()
    quote = "Honestly it's a bit more than three years at Donaustadt."
    args = NoteCvDifferenceArgs(
        requirement_id="R3",
        topic="Social media years",
        cv_says="Profile states 4 years.",
        candidate_said="A bit more than three years at Donaustadt, plus a student role.",
        quote=quote,
    )
    answers.append({
        "kind": "cv_difference",
        "question_id": args.requirement_id or args.topic,
        "summary": args.candidate_said,
        "quote": args.quote,
        "extra_json": args.model_dump(),
    })
    profile, report = profile_builder.build_profile(
        job, cv, plan, answers, visual, turns, date(2026, 12, 18))
    assert [d.topic for d in profile.differences_from_cv] == ["Social media years"]
    assert profile.differences_from_cv[0].cv_says == "Profile states 4 years."
    assert next(r for r in profile.requirements if r.requirement_id == "R3").status == "differs_from_cv"
    assert report["evaluative_language"] == []


def test_logistics_row_overrides_parsed_date():
    job, cv, plan, answers, visual, turns = _sofia_inputs()
    args = SaveLogisticsArgs(
        earliest_start_text="sofort",
        earliest_start_date=None,
        hours_per_week=30,
        work_format_note="30 hours",
    )
    answers.append({
        "kind": "logistics",
        "question_id": "logistics",
        "summary": args.earliest_start_text or "",
        "extra_json": args.model_dump(),
    })
    profile, _ = profile_builder.build_profile(
        job, cv, plan, answers, visual, turns, date(2026, 12, 18))
    assert profile.logistics.earliest_start_text == "sofort"
    assert profile.logistics.earliest_start_date == "2026-12-18"
    assert profile.logistics.hours_per_week == 30
    assert profile.logistics.work_format_note == "30 hours"


def test_handle_tool_cv_difference_and_logistics():
    names = {tool["name"]: tool["description"] for tool in VOICE_TOOLS}
    assert "note_cv_difference" in names and "save_logistics" in names
    for description in (names["note_cv_difference"], names["save_logistics"]):
        low = description.lower()
        assert "score" not in low and "rating" not in low and "recommend" not in low

    init_db()
    plan = {
        "requirement_coverage": [],
        "questions": [],
        "language_check": None,
        "logistics_questions": [
            {"id": "L1", "topic": "start_date", "question": "When could you start?"},
        ],
        "opening": "Hello",
        "consent_question": "Is that okay?",
        "closing": "Goodbye",
    }
    with Session(db_engine) as s:
        job_row = Job(title="Operations", company="Praterwerk GmbH", raw_text="Operations role",
                      parsed_json={"title": "Operations", "logistics": {}})
        s.add(job_row)
        s.commit()
        s.refresh(job_row)
        cand = Candidate(job_id=job_row.id, name="Tool Test", cv_text="cv", status="PLANNED")
        s.add(cand)
        s.commit()
        s.refresh(cand)
        plan_row = InterviewPlanRow(candidate_id=cand.id, plan_json=plan)
        s.add(plan_row)
        s.commit()
        s.refresh(plan_row)
        call = Call(candidate_id=cand.id, plan_id=plan_row.id, token=f"t3-{uuid.uuid4().hex}")
        s.add(call)
        s.commit()
        s.refresh(call)
        call_id = call.id

    engine = CallEngine(call_id)
    prompt = engine.system_prompt()
    assert "note_cv_difference" in prompt
    assert "save_logistics" in prompt
    assert "save_visual_evidence" in prompt and "people or faces" in prompt
    diff_args = {
        "requirement_id": "R3",
        "topic": "Social media years",
        "cv_says": "Profile states 4 years.",
        "candidate_said": "A bit more than three years at Donaustadt.",
        "quote": "Honestly it's a bit more than three years at Donaustadt.",
    }
    logistics_args = {
        "earliest_start_text": "I could start on the first of February.",
        "earliest_start_date": "2027-02-01",
        "hours_per_week": 38.5,
        "work_format_note": "Three office days at Praterstern.",
    }
    bad = engine.handle_tool("save_logistics", {"earliest_start_date": "18.12.2026"})
    assert bad["ok"] is False
    assert engine.handle_tool("note_cv_difference", diff_args) == {"ok": True}
    assert engine.handle_tool("save_logistics", logistics_args) == {"ok": True}

    with Session(db_engine) as s:
        stored = list(s.exec(select(Answer).where(Answer.call_id == call_id)).all())
    by_kind = {row.kind: row for row in stored}
    assert set(by_kind) == {"cv_difference", "logistics"}
    assert by_kind["cv_difference"].question_id == "R3"
    assert by_kind["cv_difference"].summary == diff_args["candidate_said"]
    assert by_kind["cv_difference"].quote == diff_args["quote"]
    assert by_kind["cv_difference"].extra_json == NoteCvDifferenceArgs(**diff_args).model_dump()
    assert by_kind["logistics"].question_id == "logistics"
    assert by_kind["logistics"].summary == logistics_args["earliest_start_text"]
    assert by_kind["logistics"].extra_json == SaveLogisticsArgs(**logistics_args).model_dump()

    job, cv, interview, answers, visual, turns = _sofia_inputs()
    for row in stored:
        answers.append({
            "question_id": row.question_id,
            "summary": row.summary,
            "quote": row.quote,
            "language": row.language,
            "kind": row.kind,
            "extra_json": row.extra_json,
        })
    profile = profile_builder.build_profile_rules(
        job, cv, interview, answers, visual, turns, date(2026, 12, 18))
    assert [item.topic for item in profile.differences_from_cv] == ["Social media years"]
    assert profile.differences_from_cv[0].cv_says == "Profile states 4 years."
    assert profile.differences_from_cv[0].candidate_said == "A bit more than three years at Donaustadt."
    assert next(item for item in profile.requirements if item.requirement_id == "R3").status == "differs_from_cv"
    assert profile.logistics.earliest_start_text == "I could start on the first of February."
    assert profile.logistics.earliest_start_date == "2027-02-01"
    assert profile.logistics.hours_per_week == 38.5
    assert profile.logistics.work_format_note == "Three office days at Praterstern."
