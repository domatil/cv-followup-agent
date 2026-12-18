"""Rule-based call planner: job + CV profile -> PlannerOutput, without any LLM.

Questions come only from facts that are unclear or missing in the CV: date gaps,
contradictions, vague claims and must requirements the CV does not cover. Neutral wording,
max ~5 minutes, audio only, never protected topics. guardrails.filter_plan still runs after.
"""
from __future__ import annotations

import re

from ..schemas.cv import CVProfile
from ..schemas.job import JobParsed
from ..schemas.plan import PlannerOutput

STOP = {"and", "or", "the", "with", "for", "at", "least", "level", "higher", "experience", "years", "year",
        "similar", "role", "confident", "use", "simple", "basic", "data", "skills", "in", "of", "a", "an",
        "e.g", "eg", "hands-on", "running", "paid", "organic", "production", "related", "field", "team",
        "meetings", "designing", "maintaining", "system", "degree"}
LEVELS = ["a1", "a2", "b1", "b2", "c1", "c2", "native"]
MAX_CONTENT_QUESTIONS = 6
BUDGET_SECONDS = 300


def _keywords(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z+#.\-]{1,}", text)
    return [w.lower().strip(".") for w in words if w.lower().strip(".") not in STOP and len(w) > 2]


def _cv_blob(cv: CVProfile) -> tuple[str, str]:
    """Text with context (experience) and skills-only text."""
    exp = " ".join(f"{e.role} {e.description} {' '.join(e.skills_mentioned)}" for e in cv.experience)
    with_ctx = " ".join(f"{s.name} {s.context}" for s in cv.skills if s.context or s.experience_ids)
    bare = " ".join(s.name for s in cv.skills if not s.context and not s.experience_ids)
    edu = " ".join(f"{e.degree} {e.field or ''} {e.institution}" for e in cv.education)
    return f"{exp} {with_ctx} {edu}".lower(), bare.lower()


def _lang_level(cv: CVProfile, code: str) -> str | None:
    for lang in cv.languages:
        if lang.language == code:
            return (lang.stated_level or "").lower()
    return None


def _coverage(job: JobParsed, cv: CVProfile) -> list[dict]:
    rows = []
    ctx_text, bare_text = _cv_blob(cv)
    for req in job.requirements:
        if req.category == "language":
            code = "de" if re.search(r"german|deutsch", req.text, re.I) else "en"
            want = next((w.lower() for w in re.findall(r"\b[ABC][12]\b", req.text)), "b2")
            have = _lang_level(cv, code)
            if have in LEVELS and LEVELS.index(have) >= LEVELS.index(want):
                rows.append({"requirement_id": req.id, "cv_status": "confirmed", "cv_evidence": "Languages section",
                             "note": f"{code.upper()} {have} stated in the CV."})
            else:
                rows.append({"requirement_id": req.id, "cv_status": "unclear" if have else "missing",
                             "cv_evidence": "Languages section" if have else None,
                             "note": f"Stated level: {have or 'not given'}."})
            continue
        if req.category == "education":
            ok = any(e.degree for e in cv.education)
            rows.append({"requirement_id": req.id, "cv_status": "confirmed" if ok else "missing",
                         "cv_evidence": "Education section" if ok else None,
                         "note": "Degree listed." if ok else "No degree listed."})
            continue
        words = _keywords(req.text)
        hit_ctx = [w for w in words if w in ctx_text]
        hit_bare = [w for w in words if w in bare_text]
        if hit_ctx:
            rows.append({"requirement_id": req.id, "cv_status": "confirmed", "cv_evidence": "Experience or skills",
                         "note": f"Mentioned with context: {', '.join(hit_ctx[:3])}."})
        elif hit_bare:
            rows.append({"requirement_id": req.id, "cv_status": "unclear", "cv_evidence": "Skills section",
                         "note": f"Listed without context: {', '.join(hit_bare[:3])}."})
        else:
            rows.append({"requirement_id": req.id, "cv_status": "missing", "cv_evidence": None,
                         "note": "Not stated in the CV."})
    return rows


def _req_for(text: str, job: JobParsed) -> str | None:
    words = set(_keywords(text))
    best, score = None, 0
    for req in job.requirements:
        n = len(words & set(_keywords(req.text)))
        if n > score:
            best, score = req.id, n
    return best


def plan_by_rules(job: JobParsed, cv: CVProfile) -> PlannerOutput:
    coverage = _coverage(job, cv)
    by_id = {r["requirement_id"]: r for r in coverage}
    questions: list[dict] = []

    def add(rid, source, ref, text, seconds, lang="en"):
        questions.append({"id": f"Q{len(questions) + 1}", "requirement_id": rid, "source": source,
                          "source_ref": ref, "question": text, "follow_up_if": "Answer has no concrete example",
                          "follow_up": "Could you give one concrete example?", "max_seconds": seconds,
                          "language": lang})

    for gap in cv.gaps[:1]:
        add(None, "gap", gap.id, f"Your CV shows a gap between {gap.start} and {gap.end}. "
                                 "What were you doing during that time?", 50)
    for inc in cv.inconsistencies[:1]:
        add(_req_for(inc.description, job), "inconsistency", inc.id,
            f"In your CV: {inc.description} Could you walk me through how this adds up?", 45)
    for v in cv.vague_claims[:2]:
        add(_req_for(v.text, job), "vague_claim", v.id,
            f"Your CV mentions \"{v.text}\". Can you give one concrete example: where, for how long and what "
            "exactly you did?", 40)
    for req in job.requirements:
        if len(questions) >= MAX_CONTENT_QUESTIONS - 1:
            break
        row = by_id.get(req.id)
        if req.type == "must" and req.category != "language" and row and row["cv_status"] != "confirmed":
            if any(q["requirement_id"] == req.id for q in questions):
                continue
            add(req.id, "requirement", None,
                f"The role asks for: {req.text}. Where have you done this so far, and for how long?", 40)

    language_check = None
    de_req = next((r for r in job.requirements if r.category == "language" and re.search(r"german|deutsch", r.text, re.I)), None)
    if de_req:
        add(de_req.id, "requirement", None,
            "Können Sie kurz beschreiben, was Sie in Ihrer aktuellen oder letzten Rolle an einem typischen Tag machen?",
            35, "de")
        language_check = {"language": "de", "requirement_id": de_req.id,
                          "switch_before_question_id": questions[-1]["id"],
                          "transition_line": "Lassen Sie uns für eine Frage kurz auf Deutsch weitermachen."}

    while sum(q["max_seconds"] for q in questions) > BUDGET_SECONDS - 60 and len(questions) > 2:
        drop = next((q for q in reversed(questions) if q["source"] == "vague_claim"), None) or questions[-2]
        questions.remove(drop)
    for i, q in enumerate(questions, 1):
        old = q["id"]
        q["id"] = f"Q{i}"
        if language_check and language_check["switch_before_question_id"] == old:
            language_check["switch_before_question_id"] = q["id"]

    log = job.logistics
    logistics = [{"id": "L1", "topic": "start_date",
                  "question": f"The role starts {('in ' + log.start_date) if log.start_date else 'soon'}. "
                              "When could you start?"}]
    if log.hours_per_week or log.work_format:
        parts = []
        if log.hours_per_week:
            parts.append(f"{log.hours_per_week:g} hours per week")
        if log.work_format:
            parts.append(log.work_format)
        logistics.append({"id": "L2", "topic": "work_format",
                          "question": f"The role is {', '.join(parts)}. Does that work for you?"})
    return PlannerOutput.model_validate({"requirement_coverage": coverage, "questions": questions,
                                         "language_check": language_check, "logistics_questions": logistics})
