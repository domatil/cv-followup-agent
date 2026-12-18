"""Build an EnrichedProfile from the plan, tool-call rows and transcript.

Rules only. This module does not call an LLM.
"""
import re
from datetime import date

from dateutil.relativedelta import relativedelta
from rapidfuzz import fuzz

from ..schemas.cv import CVProfile
from ..schemas.job import JobParsed
from ..schemas.plan import InterviewPlan, Question
from ..schemas.profile import (
    CVDifference,
    ClaimClarified,
    EnrichedProfile,
    GapClarified,
    LanguageSegment,
    ProfileLogistics,
    Quote,
    RequirementResult,
    VisualEvidence,
)
from ..schemas.voice import TranscriptTurn
from . import guardrails
from .tracing import observe

_PRIVATE = "Candidate mentioned private reasons"

_MONTHS = {
    "january": 1, "januar": 1, "jan": 1,
    "february": 2, "februar": 2, "feb": 2,
    "march": 3, "maerz": 3, "marz": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5, "mai": 5,
    "june": 6, "juni": 6, "jun": 6,
    "july": 7, "juli": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oktober": 10, "oct": 10, "okt": 10,
    "november": 11, "nov": 11,
    "december": 12, "dezember": 12, "dec": 12, "dez": 12,
}
_MONTH_ALT = "|".join(sorted(_MONTHS, key=len, reverse=True))

_ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
    "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14,
    "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18,
    "nineteenth": 19, "twentieth": 20, "twenty-first": 21, "twenty first": 21,
    "thirtieth": 30, "thirty-first": 31, "thirty first": 31,
    "erste": 1, "ersten": 1, "erster": 1, "erstem": 1, "erstes": 1,
    "zweite": 2, "zweiten": 2, "zweiter": 2, "zweites": 2,
    "dritte": 3, "dritten": 3, "dritter": 3, "drittes": 3,
}
_ORD_ALT = "|".join(sorted(_ORDINALS, key=len, reverse=True))

_NUM_WORDS = {
    "a": 1, "an": 1, "one": 1,
    "ein": 1, "eine": 1, "einem": 1, "einen": 1, "einer": 1,
    "two": 2, "zwei": 2,
    "three": 3, "drei": 3,
    "four": 4, "vier": 4,
    "five": 5, "fuenf": 5,
    "six": 6, "sechs": 6,
    "seven": 7, "sieben": 7,
    "eight": 8, "acht": 8,
    "nine": 9, "neun": 9,
    "ten": 10, "zehn": 10,
    "eleven": 11, "elf": 11,
    "twelve": 12, "zwoelf": 12,
}
_NUM_ALT = "|".join(sorted(_NUM_WORDS, key=len, reverse=True))

_ISO_RX = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DMY_RX = re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b")
_YEAR_MONTH_RX = re.compile(rf"\b(\d{{4}})\s+({_MONTH_ALT})\b")
_DAY_MONTH_RX = re.compile(
    rf"(?:(?:am|den|the)\s+|\b)(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\.?\s*(?:of\s+)?({_MONTH_ALT})\b(?:\s+(\d{{4}}))?"
)
_WORD_MONTH_RX = re.compile(
    rf"(?:(?:am|den|the)\s+|\b)({_ORD_ALT})\s+(?:of\s+)?({_MONTH_ALT})\b(?:\s+(\d{{4}}))?"
)
_MONTH_DAY_RX = re.compile(
    rf"\b({_MONTH_ALT})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,)?(?:\s+(\d{{4}}))?\b"
)
_BARE_MONTH_RX = re.compile(rf"\b({_MONTH_ALT})(?:\s+(\d{{4}}))?\b")
_RELATIVE_RX = re.compile(rf"\bin\s+(\d+|{_NUM_ALT})\s+(?:months?|monate?n?)\b")
_SOON_RX = re.compile(r"\b(?:ab\s+sofort|sofort|immediately|right away|asap)\b")
_HOURS_RX = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:hours?|stunden|std\.?|h)\b", re.IGNORECASE)
_MAY_PREFIX_RX = re.compile(r"(?:in|im|am|ab|of|early|late|mid|end|anfang|mitte|ende)\s+$")


def _fold(text: str) -> str:
    return (text.lower()
            .replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss"))


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _resolve_date(year: int | None, month: int, day: int, call_date: date) -> date | None:
    """Place a month and day on the call year, or the next year if that day has passed."""
    if year:
        return _safe_date(year, month, day)
    this_year = _safe_date(call_date.year, month, day)
    if this_year is None:
        return None
    if this_year < call_date:
        return _safe_date(call_date.year + 1, month, day)
    return this_year


def _remember(found: list[tuple[int, int, date]], start: int, end: int, value: date | None) -> None:
    if value is None:
        return
    for old_start, old_end, _ in found:
        if not (end <= old_start or start >= old_end):
            return
    found.append((start, end, value))


def parse_start_date(text: str, call_date: date) -> str | None:
    """Normalise a start-date answer to YYYY-MM-DD.

    Handles ISO dates, month names in English and German, "first of February",
    "in one month" and "sofort". An explicit calendar date wins over a relative phrase.
    """
    if not text or not text.strip():
        return None
    folded = _fold(text)
    found: list[tuple[int, int, date]] = []

    for match in _ISO_RX.finditer(folded):
        _remember(found, match.start(), match.end(),
                  _safe_date(int(match.group(1)), int(match.group(2)), int(match.group(3))))
    for match in _DMY_RX.finditer(folded):
        _remember(found, match.start(), match.end(),
                  _safe_date(int(match.group(3)), int(match.group(2)), int(match.group(1))))
    for match in _YEAR_MONTH_RX.finditer(folded):
        _remember(found, match.start(), match.end(),
                  _safe_date(int(match.group(1)), _MONTHS[match.group(2)], 1))
    for match in _WORD_MONTH_RX.finditer(folded):
        _remember(found, match.start(), match.end(),
                  _resolve_date(int(match.group(3)) if match.group(3) else None,
                                _MONTHS[match.group(2)], _ORDINALS[match.group(1)], call_date))
    for match in _DAY_MONTH_RX.finditer(folded):
        _remember(found, match.start(), match.end(),
                  _resolve_date(int(match.group(3)) if match.group(3) else None,
                                _MONTHS[match.group(2)], int(match.group(1)), call_date))
    for match in _MONTH_DAY_RX.finditer(folded):
        _remember(found, match.start(), match.end(),
                  _resolve_date(int(match.group(3)) if match.group(3) else None,
                                _MONTHS[match.group(1)], int(match.group(2)), call_date))
    if found:
        found.sort()
        return found[-1][2].isoformat()

    bare: list[tuple[int, date]] = []
    for match in _BARE_MONTH_RX.finditer(folded):
        name = match.group(1)
        year = int(match.group(2)) if match.group(2) else None
        if name == "may" and year is None and not _MAY_PREFIX_RX.search(folded[max(0, match.start() - 12):match.start()]):
            continue
        resolved = _resolve_date(year, _MONTHS[name], 1, call_date)
        if resolved:
            bare.append((match.start(), resolved))
    if bare:
        bare.sort()
        return bare[-1][1].isoformat()

    relative = list(_RELATIVE_RX.finditer(folded))
    if relative:
        token = relative[-1].group(1)
        months = int(token) if token.isdigit() else _NUM_WORDS[token]
        return (call_date + relativedelta(months=months)).isoformat()

    if _SOON_RX.search(folded):
        return call_date.isoformat()
    return None


def _parse_hours(text: str) -> float | None:
    match = _HOURS_RX.search(text)
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", "."))
    except ValueError:
        return None


def _as_float(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _kind(row: dict) -> str:
    return str(row.get("kind") or "answer")


def _extra(row: dict) -> dict:
    extra = row.get("extra_json")
    return extra if isinstance(extra, dict) else {}


def _statement(text: str | None) -> str | None:
    """Candidate text for the profile, with protected topics left out."""
    if text is None:
        return None
    cleaned = str(text).strip()
    if not cleaned:
        return None
    if guardrails.protected_topic_hits(cleaned):
        return _PRIVATE
    return cleaned


def _as_quote(text: str | None, transcript: list[TranscriptTurn]) -> Quote | None:
    spoken = _statement(text)
    if not spoken or spoken == _PRIVATE:
        return None
    low = spoken.lower()
    candidates = [t for t in transcript if t.speaker == "candidate" and t.text.strip()]
    for turn in candidates:
        body = turn.text.lower()
        if low in body or body in low:
            return Quote(text=spoken, turn_id=turn.turn_id)
    if not candidates:
        return Quote(text=spoken, turn_id="")
    best = max(candidates, key=lambda t: fuzz.partial_ratio(low, t.text.lower()))
    if fuzz.partial_ratio(low, best.text.lower()) >= 85:
        return Quote(text=spoken, turn_id=best.turn_id)
    return Quote(text=spoken, turn_id="")


def _rows_for(by_q: dict[str, list[dict]], question_id: str) -> list[dict]:
    return by_q.get(question_id, [])


def _explained(rows: list[dict], transcript: list[TranscriptTurn]) -> tuple[str, list[Quote]]:
    parts: list[str] = []
    quotes: list[Quote] = []
    for row in rows:
        spoken = _statement(row.get("summary") or row.get("quote"))
        if spoken and spoken not in parts:
            parts.append(spoken)
        if spoken == _PRIVATE:
            continue
        quote = _as_quote(row.get("quote"), transcript)
        if quote:
            quotes.append(quote)
    return " ".join(parts), quotes


def _cv_note(plan: InterviewPlan, requirement_id: str) -> str | None:
    coverage = next((c for c in plan.requirement_coverage if c.requirement_id == requirement_id), None)
    if coverage is None:
        return None
    return coverage.cv_evidence or coverage.note or None


def _covers(row: dict, question: Question) -> bool:
    extra = _extra(row)
    requirement_id = extra.get("requirement_id") or row.get("requirement_id")
    if requirement_id and question.requirement_id and requirement_id == question.requirement_id:
        return True
    question_id = row.get("question_id")
    if question_id and (question_id == question.id or question_id == question.requirement_id):
        return True
    topic = str(extra.get("topic") or row.get("topic") or "")
    return bool(question.source_ref and question.source_ref in topic)


def _difference_from_row(row: dict, transcript: list[TranscriptTurn]) -> CVDifference | None:
    extra = _extra(row)
    topic = str(extra.get("topic") or row.get("topic") or row.get("question_id") or "CV")
    cv_says = str(extra.get("cv_says") or row.get("cv_says") or "")
    said = _statement(str(extra.get("candidate_said") or row.get("candidate_said") or row.get("summary") or ""))
    quote_text = extra.get("quote") if extra.get("quote") is not None else row.get("quote")
    quotes: list[Quote] = []
    if said != _PRIVATE:
        quote = _as_quote(None if quote_text is None else str(quote_text), transcript)
        if quote:
            quotes.append(quote)
    if not topic and not cv_says and not said:
        return None
    return CVDifference(topic=topic, cv_says=cv_says, candidate_said=said or "", quotes=quotes)


def _visuals(answers: list[dict], visual_evidence: list[dict]) -> list[dict]:
    items: list[dict] = []
    seen: set[tuple] = set()
    sources = list(visual_evidence or []) + [row for row in answers if _kind(row) == "visual_evidence"]
    for src in sources:
        item = {
            "question_id": src.get("question_id") or "",
            "description": src.get("description") or src.get("summary") or "",
            "snapshot_url": src.get("snapshot_url"),
        }
        key = (item["question_id"], item["description"], item["snapshot_url"])
        if key in seen:
            continue
        seen.add(key)
        items.append(item)
    return items


def _answer_language(rows: list[dict], transcript: list[TranscriptTurn]) -> str | None:
    for row in rows:
        if row.get("language"):
            return row["language"]
    for row in rows:
        quote = _as_quote(row.get("quote"), transcript)
        if not quote:
            continue
        turn = next((t for t in transcript if t.turn_id == quote.turn_id), None)
        if turn and turn.lang:
            return turn.lang
    return None


def _languages(transcript: list[TranscriptTurn]) -> list[str]:
    found: list[str] = []
    for turn in transcript:
        if turn.lang and turn.lang not in found:
            found.append(turn.lang)
    return found


def _language_segment(plan: InterviewPlan, by_q: dict[str, list[dict]], transcript: list[TranscriptTurn]) -> LanguageSegment | None:
    langs = _languages(transcript)
    primary = langs[0] if langs else None
    target = None
    if plan.language_check and any(t.lang == plan.language_check.language for t in transcript):
        if plan.language_check.language != primary:
            target = plan.language_check.language
    if target is None:
        target = next((lang for lang in langs if lang != primary), None)
    if not target:
        return None

    quotes: list[Quote] = []
    count = 0
    for question in plan.questions:
        rows = _rows_for(by_q, question.id)
        if not rows or _answer_language(rows, transcript) != target:
            continue
        count += 1
        for row in rows:
            if _statement(row.get("summary") or row.get("quote")) == _PRIVATE:
                continue
            quote = _as_quote(row.get("quote"), transcript)
            if quote:
                quotes.append(quote)
    if count == 0:
        spoken = [t for t in transcript if t.speaker == "candidate" and t.lang == target]
        if not spoken:
            return None
        count = len(spoken)
        quotes = [Quote(text=t.text, turn_id=t.turn_id) for t in spoken if not guardrails.protected_topic_hits(t.text)]
    return LanguageSegment(language=target, took_place=True, questions_answered=count, quotes=quotes)


def _logistics_from_answers(plan: InterviewPlan, by_q: dict[str, list[dict]], call_day: date) -> dict:
    texts: list[str] = []
    start_date = None
    hours = None
    note = None
    other: list[str] = []
    for question in plan.logistics_questions:
        rows = _rows_for(by_q, question.id)
        if not rows:
            continue
        blob = " ".join(filter(None, ((row.get("summary") or row.get("quote") or "").strip() for row in rows)))
        spoken = _statement(blob)
        if not spoken:
            continue
        if question.topic == "start_date":
            texts.append(spoken)
            if spoken != _PRIVATE:
                parsed = parse_start_date(spoken, call_day)
                if parsed:
                    start_date = parsed
        elif question.topic == "hours":
            if spoken != _PRIVATE and hours is None:
                hours = _parse_hours(spoken)
            other.append(spoken)
        elif question.topic == "work_format":
            note = spoken if note is None else f"{note} {spoken}"
        else:
            other.append(spoken)
    return {
        "earliest_start_text": " ".join(texts) or None,
        "earliest_start_date": start_date,
        "hours_per_week": hours,
        "work_format_note": note,
        "other": other,
    }


def _normalise_stored_date(value, call_day: date) -> str | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    return parse_start_date(text, call_day)


def _logistics(answers: list[dict], plan: InterviewPlan, by_q: dict[str, list[dict]], transcript: list[TranscriptTurn],
              call_day: date) -> ProfileLogistics:
    base = _logistics_from_answers(plan, by_q, call_day)
    row_text = row_date = row_note = None
    row_hours = None
    saw = False
    for row in answers:
        if _kind(row) != "logistics":
            continue
        saw = True
        extra = _extra(row)
        if extra.get("earliest_start_text"):
            row_text = _statement(str(extra["earliest_start_text"]))
        if extra.get("earliest_start_date"):
            row_date = _normalise_stored_date(extra["earliest_start_date"], call_day)
        if extra.get("hours_per_week") is not None:
            row_hours = _as_float(extra["hours_per_week"])
        if extra.get("work_format_note"):
            row_note = _statement(str(extra["work_format_note"]))
    if saw and row_text and row_text != _PRIVATE and not row_date:
        row_date = parse_start_date(row_text, call_day)
    if saw:
        text = row_text or base["earliest_start_text"]
        start = row_date or base["earliest_start_date"]
        hours = row_hours if row_hours is not None else base["hours_per_week"]
        note = row_note or base["work_format_note"]
        other = base["other"]
    else:
        text = base["earliest_start_text"]
        start = base["earliest_start_date"]
        hours = base["hours_per_week"]
        note = base["work_format_note"]
        other = base["other"]
    return ProfileLogistics(
        earliest_start_text=text,
        earliest_start_date=start,
        hours_per_week=hours,
        work_format_note=note,
        languages_used_in_call=_languages(transcript),
        language_segment=_language_segment(plan, by_q, transcript),
        other=other,
    )


def _requirement_status(requirement_id: str, questions: list[Question], by_q: dict[str, list[dict]],
                        diff_rows: list[dict], plan: InterviewPlan) -> str:
    answered = [q for q in questions if _rows_for(by_q, q.id)]
    linked = False
    for row in diff_rows:
        extra = _extra(row)
        if extra.get("requirement_id") == requirement_id or row.get("requirement_id") == requirement_id:
            linked = True
            break
        if row.get("question_id") == requirement_id or any(_covers(row, q) for q in questions):
            linked = True
            break
    if linked or any(q.source == "inconsistency" for q in answered):
        return "differs_from_cv"
    coverage = next((c for c in plan.requirement_coverage if c.requirement_id == requirement_id), None)
    if not answered:
        return "not_discussed"
    if coverage and coverage.cv_status == "confirmed":
        return "confirmed"
    return "clarified"


def build_profile_rules(
    job: JobParsed,
    cv: CVProfile,
    plan: InterviewPlan,
    answers: list[dict],
    visual_evidence: list[dict],
    transcript: list[TranscriptTurn],
    call_date: date | None = None,
    *,
    language_checked: bool = True,
) -> EnrichedProfile:
    """Assemble the profile from requirement coverage, saved rows and the transcript."""
    call_day = call_date or date.today()
    rows = [row for row in answers if isinstance(row, dict)]
    answer_rows = [row for row in rows if _kind(row) == "answer"]
    diff_rows = [row for row in rows if _kind(row) == "cv_difference"]
    by_q: dict[str, list[dict]] = {}
    for row in answer_rows:
        question_id = row.get("question_id")
        if question_id:
            by_q.setdefault(str(question_id), []).append(row)
    questions_by_id = {q.id: q for q in plan.questions}

    results: list[RequirementResult] = []
    for req in job.requirements:
        questions = [q for q in plan.questions if q.requirement_id == req.id]
        facts: list[str] = []
        quotes: list[Quote] = []
        for question in questions:
            for row in _rows_for(by_q, question.id):
                spoken = _statement(row.get("summary"))
                if spoken and spoken not in facts:
                    facts.append(spoken)
                if spoken == _PRIVATE:
                    continue
                quote = _as_quote(row.get("quote"), transcript)
                if quote:
                    quotes.append(quote)
        visuals = []
        for item in _visuals(rows, visual_evidence):
            question = questions_by_id.get(item["question_id"])
            if question and question.requirement_id == req.id:
                visuals.append(VisualEvidence(question_id=item["question_id"], description=item["description"] or "",
                                               snapshot_url=item["snapshot_url"]))
        results.append(RequirementResult(
            requirement_id=req.id,
            requirement_text=req.text,
            status=_requirement_status(req.id, questions, by_q, diff_rows, plan),
            facts=facts,
            quotes=quotes,
            cv_note=_cv_note(plan, req.id),
            visual_evidence=visuals,
        ))

    gaps: list[GapClarified] = []
    claims: list[ClaimClarified] = []
    for question in plan.questions:
        owned = _rows_for(by_q, question.id)
        if not owned or question.source not in {"gap", "vague_claim"}:
            continue
        explanation, quotes = _explained(owned, transcript)
        if not explanation and not quotes:
            continue
        if question.source == "gap":
            gaps.append(GapClarified(gap_id=question.source_ref or question.id, explanation=explanation, quotes=quotes))
        else:
            claims.append(ClaimClarified(claim_id=question.source_ref or question.id, explanation=explanation, quotes=quotes))

    differences: list[CVDifference] = []
    for row in diff_rows:
        diff = _difference_from_row(row, transcript)
        if diff:
            differences.append(diff)
    for question in plan.questions:
        if question.source != "inconsistency" or not _rows_for(by_q, question.id):
            continue
        if any(_covers(row, question) for row in diff_rows):
            continue
        inconsistency = next((item for item in cv.inconsistencies if item.id == question.source_ref), None)
        explanation, quotes = _explained(_rows_for(by_q, question.id), transcript)
        differences.append(CVDifference(
            topic=question.source_ref or question.id,
            cv_says=inconsistency.description if inconsistency else "",
            candidate_said=explanation,
            quotes=quotes,
        ))

    open_points: list[str] = []
    must_ids = {req.id for req in job.requirements if req.type == "must"}
    for result in results:
        if result.requirement_id in must_ids and result.status == "not_discussed":
            open_points.append(f"{result.requirement_id} was not discussed.")
    for question in plan.questions:
        if question.id not in by_q:
            open_points.append(f"{question.id} was not answered.")
    for question in plan.logistics_questions:
        if question.id not in by_q:
            open_points.append(f"{question.id} was not answered.")
    if not language_checked and plan.language_check is not None:
        open_points.append("Language not checked in the call")

    return EnrichedProfile(
        requirements=results,
        gaps_clarified=gaps,
        vague_claims_clarified=claims,
        differences_from_cv=differences,
        logistics=_logistics(rows, plan, by_q, transcript, call_day),
        open_points=open_points,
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
    *,
    language_checked: bool = True,
) -> tuple[EnrichedProfile, dict]:
    profile = build_profile_rules(
        job, cv, plan, answers, visual_evidence, transcript, call_date, language_checked=language_checked)
    profile, dropped = guardrails.verify_quotes(profile, transcript)
    report = {"dropped_quotes": dropped, "evaluative_language": guardrails.evaluative_language(profile)}
    return profile, report
