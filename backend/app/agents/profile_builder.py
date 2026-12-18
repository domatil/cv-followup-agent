import json
from datetime import date
from pathlib import Path

from ..schemas.cv import CVProfile
from ..schemas.job import JobParsed
from ..schemas.plan import InterviewPlan
from ..schemas.profile import EnrichedProfile, ProfileLogistics, RequirementResult
from ..schemas.voice import TranscriptTurn
from . import fixtures, guardrails, llm
from .tracing import observe

PROMPT = (Path(__file__).parent / "prompts" / "profile_builder.md").read_text(encoding="utf-8")


def _empty_profile(job: JobParsed) -> EnrichedProfile:
    return EnrichedProfile(
        requirements=[
            RequirementResult(requirement_id=r.id, requirement_text=r.text, status="not_discussed", facts=[],
                              quotes=[], cv_note=None, visual_evidence=[])
            for r in job.requirements
        ],
        gaps_clarified=[], vague_claims_clarified=[], differences_from_cv=[],
        logistics=ProfileLogistics(earliest_start_text=None, earliest_start_date=None, hours_per_week=None,
                                   work_format_note=None, languages_used_in_call=[], language_segment=None, other=[]),
        open_points=["Call transcript not processed (mock mode, no fixture)"],
    )


@observe(name="profile_builder")
def build_profile(
    job: JobParsed,
    cv: CVProfile,
    plan: InterviewPlan,
    answers: list[dict],
    visual_evidence: list[dict],
    transcript: list[TranscriptTurn],
    call_date: date | None = None,
) -> tuple[EnrichedProfile, dict]:
    def mock() -> EnrichedProfile:
        data = fixtures.load("profile", fixtures.slugify(cv.candidate.full_name))
        return EnrichedProfile.model_validate(data) if data else _empty_profile(job)

    user = "\n\n".join([
        f"Call date: {(call_date or date.today()).isoformat()}",
        f"Job requirements:\n{job.model_dump_json(indent=1)}",
        f"CV profile:\n{cv.model_dump_json(indent=1)}",
        f"Interview plan:\n{plan.model_dump_json(indent=1)}",
        f"Answers saved during the call:\n{json.dumps(answers, ensure_ascii=False, indent=1)}",
        f"Visual evidence (screen share):\n{json.dumps(visual_evidence, ensure_ascii=False, indent=1)}",
        "Transcript:\n" + "\n".join(f"[{t.turn_id}] {t.speaker}: {t.text}" for t in transcript),
    ])
    profile = llm.structured(name="profile_builder", system=PROMPT, user=user, schema=EnrichedProfile, mock=mock)
    profile, dropped = guardrails.verify_quotes(profile, transcript)
    report = {"dropped_quotes": dropped, "evaluative_language": guardrails.evaluative_language(profile)}
    return profile, report
