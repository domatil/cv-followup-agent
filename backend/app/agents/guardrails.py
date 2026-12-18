"""Deterministic guardrails around the LLM agents.

1. Planner: drop questions that touch protected topics (EN + DE keyword filter).
2. Profile builder: drop quotes that are not verbatim in a candidate turn of the transcript.
3. Profile builder: flag evaluative wording in facts (no scoring, no judgement).
"""
import re
import unicodedata

from ..schemas.plan import InterviewPlan
from ..schemas.profile import EnrichedProfile, Quote
from ..schemas.voice import TranscriptTurn
from . import tracing

PROTECTED_PATTERNS = [
    # age
    r"\bage\b", r"\bhow old\b", r"\bborn\b", r"\bbirth", r"\balter\b", r"\bwie alt\b", r"\bgeburt",
    # family / children / pregnancy / relationship
    r"\bfamily\b", r"\bfamilie", r"\bchild", r"\bkids?\b", r"\bkinder", r"\bpregnan", r"\bschwanger", r"\bmarri", r"\bverheirat",
    r"\bhusband\b", r"\bwife\b", r"\bboyfriend\b", r"\bgirlfriend\b", r"\bspouse\b", r"\bfamilienstand", r"\bparental\b", r"\bkarenz",
    r"\bmaternity\b", r"\bmutterschutz",
    # religion
    r"\breligio", r"\bchurch\b", r"\bkirche", r"\bfaith\b", r"\bglaube",
    # health / disability
    r"\bhealth", r"\bgesundheit", r"\bsick", r"\bkrank", r"\billness", r"\bdisab", r"\bbehinder", r"\bmedical\b",
    # origin / ethnicity / nationality
    r"\bethnic", r"\bnationalit", r"\bstaatsb", r"\bwhere are you from\b", r"\bwoher kommen\b", r"\bherkunft",
    r"\borigin\b", r"\bnative country\b", r"\brace\b", r"\bpassport\b",
    # politics / union / sexual orientation
    r"\bpolitic", r"\bunion member", r"\bgewerkschaft", r"\bsexual", r"\borientation\b",
]
_PROTECTED_RE = re.compile("|".join(PROTECTED_PATTERNS), re.IGNORECASE)

EVALUATIVE_PATTERNS = [
    r"\bscore", r"\brating\b", r"\brated\b", r"\bfit\b", r"\bsuitab", r"\bqualified\b", r"\bunqualified\b",
    r"\bstrong candidate", r"\bweak\b", r"\bexcellent\b", r"\bimpressive\b", r"\bpoor\b", r"\blacks\b",
    r"\brecommend", r"\bconfident(ly)?\b", r"\bnervous\b", r"\bhesitant\b", r"\benthusias",
]
_EVAL_RE = re.compile("|".join(EVALUATIVE_PATTERNS), re.IGNORECASE)


def protected_topic_hits(text: str) -> list[str]:
    return sorted({m.group(0).lower() for m in _PROTECTED_RE.finditer(text)})


def filter_plan(plan: InterviewPlan) -> InterviewPlan:
    """Remove questions (and follow-ups) touching protected topics. Logs every removal."""
    kept, removed = [], list(plan.removed_by_guardrail)
    for q in plan.questions:
        text = " ".join(filter(None, [q.question, q.follow_up]))
        hits = protected_topic_hits(text)
        if hits:
            removed.append({"id": q.id, "question": q.question, "matched": hits})
            tracing.log_event("guardrail.protected_topic", input=q.model_dump(), output={"matched": hits},
                              level="WARNING")
        else:
            kept.append(q)
    logistics_kept = []
    for lq in plan.logistics_questions:
        hits = protected_topic_hits(lq.question)
        if hits:
            removed.append({"id": lq.id, "question": lq.question, "matched": hits})
            tracing.log_event("guardrail.protected_topic", input=lq.model_dump(), output={"matched": hits},
                              level="WARNING")
        else:
            logistics_kept.append(lq)

    plan.questions = kept
    plan.logistics_questions = logistics_kept
    plan.removed_by_guardrail = removed
    if plan.language_check and plan.language_check.switch_before_question_id not in {q.id for q in kept}:
        plan.language_check.switch_before_question_id = kept[-1].id if kept else ""
    return plan


def _words(text: str) -> list[str]:
    """Words of a text, case and punctuation ignored, so only the wording counts."""
    folded = unicodedata.normalize("NFKC", text or "").lower().replace("\u2019", "'")
    return re.findall(r"[\w']+", folded)


def quote_in_turn(quote: str, turn_text: str) -> bool:
    """True when the quote is the candidate's own words: a verbatim run of words inside one turn.

    Case and punctuation do not matter. A short turn such as "Yes" never verifies a longer quote.
    """
    q, t = _words(quote), _words(turn_text)
    if not q or len(q) > len(t):
        return False
    return any(t[i:i + len(q)] == q for i in range(len(t) - len(q) + 1))


def _match_quote(quote: Quote, turns: list[TranscriptTurn]) -> Quote | None:
    candidate_turns = [t for t in turns if t.speaker == "candidate"]
    by_id = {t.turn_id: t for t in candidate_turns}
    if quote.turn_id in by_id and quote_in_turn(quote.text, by_id[quote.turn_id].text):
        return quote
    for turn in candidate_turns:
        if quote_in_turn(quote.text, turn.text):
            return Quote(text=quote.text, turn_id=turn.turn_id)
    return None


def verify_quotes(profile: EnrichedProfile, turns: list[TranscriptTurn]) -> tuple[EnrichedProfile, list[dict]]:
    """Drop every quote that is not verbatim in a candidate turn; fix wrong turn ids."""
    dropped: list[dict] = []

    def clean(quotes: list[Quote], where: str) -> list[Quote]:
        out = []
        for q in quotes:
            m = _match_quote(q, turns)
            if m:
                out.append(m)
            else:
                dropped.append({"where": where, "quote": q.text, "turn_id": q.turn_id})
        return out

    for r in profile.requirements:
        r.quotes = clean(r.quotes, f"requirement:{r.requirement_id}")
    for g in profile.gaps_clarified:
        g.quotes = clean(g.quotes, f"gap:{g.gap_id}")
    for c in profile.vague_claims_clarified:
        c.quotes = clean(c.quotes, f"claim:{c.claim_id}")
    for d in profile.differences_from_cv:
        d.quotes = clean(d.quotes, f"difference:{d.topic}")
    if profile.logistics.language_segment:
        profile.logistics.language_segment.quotes = clean(profile.logistics.language_segment.quotes, "language")
    if dropped:
        tracing.log_event("guardrail.unverified_quotes", output=dropped, level="WARNING")
    return profile, dropped


def evaluative_language(profile: EnrichedProfile) -> list[dict]:
    """Find judgement words in the agent-written text (quotes are the candidate's own words and are skipped)."""
    hits = []
    texts = []
    for r in profile.requirements:
        texts += [(f"requirement:{r.requirement_id}", f) for f in r.facts]
    texts += [(f"gap:{g.gap_id}", g.explanation) for g in profile.gaps_clarified]
    texts += [(f"claim:{c.claim_id}", c.explanation) for c in profile.vague_claims_clarified]
    texts += [("open_points", p) for p in profile.open_points]
    for where, t in texts:
        found = sorted({m.group(0).lower() for m in _EVAL_RE.finditer(t)})
        if found:
            hits.append({"where": where, "text": t, "matched": found})
    if hits:
        tracing.log_event("guardrail.evaluative_language", output=hits, level="WARNING")
    return hits
