"""Which CV passage the call page highlights while the agent asks a plan question.

The call page shows the candidate's own CV PDF. Before each question the agent sends a
"highlight" event. The browser finds the anchor texts in the PDF text layer, scrolls to them
and marks them in yellow, so the candidate sees exactly what the question is about.

Anchors are plain text snippets from the CV. A question can set them itself (Question.highlight);
otherwise they are derived from the question's source (gap, vague claim, inconsistency, requirement).
"""
import re


def _mm_yyyy(value: str | None) -> str | None:
    """'2024-01' -> '01/2024'. 'present' and unknown values -> None."""
    if not value or not re.fullmatch(r"\d{4}-\d{2}", value.strip()):
        return None
    year, month = value.strip().split("-")
    return f"{month}/{year}"


def _entry(cv: dict, entry_id: str | None) -> dict | None:
    if not entry_id:
        return None
    for entry in [*(cv.get("experience") or []), *(cv.get("education") or [])]:
        if entry.get("id") == entry_id:
            return entry
    return None


def _entry_anchors(entry: dict | None) -> list[str]:
    """Title line, organisation and start date of one CV entry."""
    if not entry:
        return []
    anchors = [entry.get("role") or entry.get("degree"), entry.get("company") or entry.get("institution"),
               _mm_yyyy(entry.get("start"))]
    return [a for a in anchors if a]


def _by_id(items: list[dict] | None, item_id: str | None) -> dict | None:
    return next((i for i in items or [] if i.get("id") == item_id), None)


def _evidence_anchor(evidence: str | None) -> list[str]:
    """'Languages: English B2' -> ['English B2']. 'E1: weekly occupancy report' -> ['weekly occupancy report']."""
    if not evidence:
        return []
    text = evidence.split(":", 1)[1] if ":" in evidence else evidence
    text = text.split(",")[0].strip()
    return [text] if text else []


def highlight_for(question: dict, cv: dict, plan: dict, lang: str = "en", job: dict | None = None) -> dict:
    """Highlight event for one question.

    groups: list of anchor lists. Each group is one place in the CV. For a gap there are two groups
    (the entry before and the entry after the gap) and the browser draws a gap marker between them.
    note: shown instead of a highlight when the CV has nothing about the topic.
    """
    qid = question.get("id")
    event = {"type": "highlight", "question_id": qid, "kind": question.get("source") or "requirement",
             "groups": [], "label": None, "note": None, "ghost": None}
    if not qid or not qid.startswith("Q"):
        return event  # logistics and closing: clear the highlight

    explicit = question.get("highlight")
    source, ref = question.get("source"), question.get("source_ref")

    if source == "gap":
        gap = _by_id(cv.get("gaps"), ref)
        if gap:
            event["groups"] = [g for g in (_entry_anchors(_entry(cv, gap.get("before"))),
                                           _entry_anchors(_entry(cv, gap.get("after")))) if g]
            start = _mm_yyyy(gap.get("start")) or gap.get("start")
            end = _mm_yyyy(gap.get("end")) or ("today" if lang == "en" else "heute")
            event["label"] = f"{'Gap' if lang == 'en' else 'Lücke'}: {start} – {end}"
    elif source == "vague_claim":
        claim = _by_id(cv.get("vague_claims"), ref)
        if claim:
            event["groups"] = [[claim["text"]]]
    elif source == "inconsistency":
        inc = _by_id(cv.get("inconsistencies"), ref)
        if inc:
            event["groups"] = [_entry_anchors(_entry(cv, r)) for r in inc.get("refs") or []]
    if source in (None, "requirement") or not event["groups"]:
        cov = next((c for c in plan.get("requirement_coverage") or []
                    if c.get("requirement_id") == question.get("requirement_id")), None)
        if cov and cov.get("cv_status") != "missing":
            anchors = _evidence_anchor(cov.get("cv_evidence"))
            if anchors:
                event["groups"] = [anchors]

    if explicit:  # set by the planner: exact snippets, shown first
        event["groups"] = [list(explicit)] + [g for g in event["groups"] if g]

    event["groups"] = [g for g in event["groups"] if g]
    if not event["groups"]:
        event["note"] = ("Your CV does not mention this yet." if lang == "en"
                         else "Dazu steht noch nichts in Ihrem Lebenslauf.")
        # written into the CV during the call, in pale italics, so the candidate sees what is asked about
        req = next((r for r in (job or {}).get("requirements") or []
                    if r.get("id") == question.get("requirement_id")), None)
        event["ghost"] = (req or {}).get("text") or question.get("question")
        event["ghost_label"] = ("Asked in the call, not in the CV yet:" if lang == "en"
                                else "Im Gespr\u00e4ch gefragt, noch nicht im Lebenslauf:")
    return event
