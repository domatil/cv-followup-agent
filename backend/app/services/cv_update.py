"""Updated CV after the call: the candidate's original CV, unchanged, plus what they added in the call.

The original pages are copied as they are (same fonts, same layout) with pymupdf's show_pdf_page. They are only
cut into horizontal slices at the places where an addition belongs, and the addition is drawn in between as a
bold text on a yellow shaded box with an orange bar, so everyone sees at once what was added in the call.
Additions without a place in the CV (for example a missing requirement or the start date) go into a final
section "Added in the call".

Safety checks (the wrong CV must never be shown):
- verify_cv_file: the PDF on disk is the candidate's CV (same text as stored at upload, name present).
- after building: every line of the original CV is still in the new PDF, in the same order, and every
  addition is in it. If a check fails, nothing is written.
"""
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pymupdf
from sqlmodel import Session, select

from ..models import Answer, Call, Candidate, InterviewPlanRow, Job
from .highlights import highlight_for

log = logging.getLogger(__name__)

UPLOADS = Path(__file__).resolve().parents[3] / "data" / "uploads"

FILL = (1.0, 0.957, 0.62)      # yellow shading
BAR = (0.878, 0.631, 0.0)      # orange accent bar
LABEL = (0.55, 0.36, 0.0)      # small label above the addition
TEXT = (0.13, 0.11, 0.0)       # bold addition text
BOTTOM = 48                    # bottom margin when a page overflows
TOP = 56                       # top margin on continuation pages
TOPICS = {"gap": "Gap", "inconsistency": "Clarified", "vague_claim": "Details", "requirement": "Requirement"}


class CvMismatch(Exception):
    """The CV file does not belong to this candidate or was changed."""


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s.lower())).strip()


def _plain(s: str) -> str:
    """Text for the built-in Helvetica (Latin-1)."""
    s = s.replace("\u2013", "-").replace("\u2014", "-").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    return s.encode("latin-1", "replace").decode("latin-1")


def verify_cv_file(cand: Candidate) -> Path:
    """Raise CvMismatch unless the stored PDF is exactly the CV this candidate uploaded."""
    if not cand.cv_pdf_path or not Path(cand.cv_pdf_path).exists():
        raise CvMismatch(f"candidate {cand.id}: CV file missing")
    with pymupdf.open(cand.cv_pdf_path) as doc:
        text = "\n".join(p.get_text() for p in doc).strip()
    if _norm(text) != _norm(cand.cv_text or ""):
        raise CvMismatch(f"candidate {cand.id}: CV file differs from the uploaded CV")
    surname = (cand.name or "").split(" ")[-1]
    if surname and _norm(surname) not in _norm(text):
        raise CvMismatch(f"candidate {cand.id}: name '{cand.name}' not found in the CV")
    return Path(cand.cv_pdf_path)


def updated_cv_path(cand_id: int) -> Path:
    return UPLOADS / f"cand{cand_id}_cv_updated.pdf"


# ---------- reading the original layout ----------

@dataclass
class Row:
    page: int
    y0: float
    y1: float
    x0: float
    block: int
    text: str


@dataclass
class Addition:
    label: str
    text: str
    row: int | None = None        # insert after (or before) this row
    before: bool = False
    ghost: bool = False           # topic not in the CV: pale italics instead of the yellow box
    extra: list = field(default_factory=list)


def _rows(doc: pymupdf.Document) -> list[Row]:
    """Visual text rows in reading order. A bullet and its text are one row."""
    rows: list[Row] = []
    for pno, page in enumerate(doc):
        spans = []
        for b in page.get_text("dict")["blocks"]:
            for line in b.get("lines", []):
                for s in line["spans"]:
                    if s["text"].strip():
                        spans.append((s, b["number"]))
        spans.sort(key=lambda t: (round(t[0]["origin"][1]), t[0]["bbox"][0]))
        for s, block in spans:
            x0, y0, _, y1 = s["bbox"]
            row = rows[-1] if rows and rows[-1].page == pno else None
            if row and (abs(y0 - row.y0) < 3 or abs(y1 - row.y1) < 3):
                row.y0, row.y1, row.x0 = min(row.y0, y0), max(row.y1, y1), min(row.x0, x0)
                row.text += " " + s["text"]
                row.block = block
            else:
                rows.append(Row(pno, y0, y1, x0, block, s["text"]))
    return rows


def _find_rows(rows: list[Row], anchors: list[str]) -> list[int]:
    """Row numbers that contain the anchors, searched in order (like the call page does)."""
    joined, owner = "", []
    for i, r in enumerate(rows):
        piece = _norm(r.text) + " "
        joined += piece
        owner += [i] * len(piece)
    hits, pos = [], 0
    for anchor in anchors:
        needle = _norm(anchor)
        if not needle:
            continue
        at = joined.find(needle, pos)
        if at < 0:
            at = joined.find(needle)
        if at < 0:
            continue
        hits += sorted({owner[i] for i in range(at, at + len(needle))})
        pos = at + len(needle)
    return hits


# ---------- drawing ----------

def _wrap(text: str, font: str, size: float, width: float) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if pymupdf.get_text_length(trial, fontname=font, fontsize=size) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _box_height(add: Addition, width: float) -> float:
    font = "heit" if add.ghost else "hebo"
    return 8 + 11 + len(_wrap(add.text, font, 9.5, width - 22)) * 12.5 + 6


def _draw_box(page: pymupdf.Page, add: Addition, x0: float, x1: float, y: float) -> float:
    h = _box_height(add, x1 - x0)
    if add.ghost:  # pale italics, readable, no shading
        page.insert_text((x0, y + 15), _plain(add.label), fontname="heit", fontsize=7.5, color=(0.54, 0.58, 0.63))
        ty = y + 28
        for line in _wrap(_plain(add.text), "heit", 9.5, x1 - x0 - 22):
            page.insert_text((x0, ty), line, fontname="heit", fontsize=9.5, color=(0.36, 0.39, 0.45))
            ty += 12.5
        return h
    rect = pymupdf.Rect(x0, y, x1, y + h)
    page.draw_rect(rect, color=None, fill=FILL)
    page.draw_rect(pymupdf.Rect(x0, y, x0 + 3.5, y + h), color=None, fill=BAR)
    page.insert_text((x0 + 12, y + 15), _plain(add.label.upper()), fontname="hebo", fontsize=7.5, color=LABEL)
    ty = y + 28
    for line in _wrap(_plain(add.text), "hebo", 9.5, x1 - x0 - 22):
        page.insert_text((x0 + 12, ty), line, fontname="hebo", fontsize=9.5, color=TEXT)
        ty += 12.5
    return h


def _stamp(page: pymupdf.Page, call_day: str) -> None:
    text = f"Updated version - additions from the call on {call_day} are shaded"
    w = pymupdf.get_text_length(text, fontname="hebo", fontsize=7.5) + 16
    r = pymupdf.Rect(page.rect.width - w - 24, 14, page.rect.width - 24, 30)
    page.draw_rect(r, color=None, fill=FILL)
    page.insert_text((r.x0 + 8, r.y0 + 11), text, fontname="hebo", fontsize=7.5, color=LABEL)


def render_updated_cv(src_path: Path, additions: list[Addition], appendix: list[Addition], call_day: str) -> bytes:
    """New PDF: original slices with the additions drawn in between, then the appendix."""
    src = pymupdf.open(src_path)
    rows = _rows(src)
    out = pymupdf.open()
    left = min((r.x0 for r in rows), default=56)

    # cut positions per source page: (y, [additions]) where additions are drawn after the slice above y
    cuts: dict[int, dict[float, list[Addition]]] = {}
    for add in additions:
        i = add.row
        r = rows[i]
        if add.before:
            prev = rows[i - 1] if i > 0 and rows[i - 1].page == r.page else None
            y = (prev.y1 + r.y0) / 2 if prev else r.y0 - 3
        else:
            nxt = rows[i + 1] if i + 1 < len(rows) and rows[i + 1].page == r.page else None
            y = (r.y1 + nxt.y0) / 2 if nxt else r.y1 + 3
        cuts.setdefault(r.page, {}).setdefault(round(y, 1), []).append(add)

    page = None
    cursor = 0.0
    W = H = 0.0

    def new_page(width: float, height: float) -> None:
        nonlocal page, cursor, W, H
        W, H = width, height
        page = out.new_page(width=width, height=height)
        cursor = TOP

    def place_slice(pno: int, top: float, bottom: float) -> None:
        """Copy [top, bottom] of source page pno; split at row gaps when it does not fit."""
        nonlocal cursor
        page_rows = [r for r in rows if r.page == pno and r.y0 >= top - 1 and r.y1 <= bottom + 1]
        while bottom - top > 0.5:
            room = H - BOTTOM - cursor
            if bottom - top <= room:
                clip = pymupdf.Rect(0, top, W, bottom)
                page.show_pdf_page(pymupdf.Rect(0, cursor, W, cursor + bottom - top), src, pno, clip=clip)
                cursor += bottom - top
                return
            fits = [(a.y1 + b.y0) / 2 for a, b in zip(page_rows, page_rows[1:])
                    if top < (a.y1 + b.y0) / 2 <= top + room]
            if fits:
                cut = max(fits)
                clip = pymupdf.Rect(0, top, W, cut)
                page.show_pdf_page(pymupdf.Rect(0, cursor, W, cursor + cut - top), src, pno, clip=clip)
                top = cut
            new_page(W, H)

    def place_box(add: Addition) -> None:
        nonlocal cursor
        h = _box_height(add, W - 2 * left)
        if cursor + h + 8 > H - BOTTOM:
            new_page(W, H)
        cursor += 4
        cursor += _draw_box(page, add, left, W - left, cursor) + 4

    for pno, spage in enumerate(src):
        new_page(spage.rect.width, spage.rect.height)
        cursor = 0.0  # the first slice brings its own top margin
        page_rows = [r for r in rows if r.page == pno]
        end = (max(r.y1 for r in page_rows) + 6) if page_rows else spage.rect.height
        top = 0.0
        for y in sorted(cuts.get(pno, {})):
            place_slice(pno, top, y)
            for add in sorted(cuts[pno][y], key=lambda a: a.before):  # gap notes sit right above the next entry
                place_box(add)
            top = y
        place_slice(pno, top, end)

    if appendix:
        if cursor + 60 > H - BOTTOM:
            new_page(W, H)
        cursor += 22
        page.insert_text((left, cursor), "Added in the call", fontname="hebo", fontsize=14, color=(0, 0, 0))
        cursor += 8
        for add in appendix:
            place_box(add)

    _stamp(out[0], call_day)
    data = out.tobytes(garbage=3, deflate=True)
    out.close()
    src.close()
    return data


def check_updated_cv(original: Path, updated: bytes, additions: list[Addition]) -> None:
    """Every original line is still there in order, and every addition is there. Raise CvMismatch otherwise."""
    with pymupdf.open(original) as doc:
        original_rows = [_norm(r.text) for r in _rows(doc)]
    with pymupdf.open(stream=updated, filetype="pdf") as doc:
        new_text = _norm(" ".join(p.get_text() for p in doc))
    pos = 0
    for line in original_rows:
        if not line:
            continue
        at = new_text.find(line, pos)
        if at < 0:
            raise CvMismatch(f"original line missing or out of order in the updated CV: {line[:60]}")
        pos = at + len(line)
    for add in additions:
        if _norm(_plain(add.text)) not in new_text:
            raise CvMismatch(f"addition missing in the updated CV: {add.text[:60]}")


# ---------- from a finished call ----------

def build_updated_cv(session: Session, call_id: int) -> Path | None:
    """Build and store the updated CV for a finished call. Returns None when nothing was added."""
    call = session.get(Call, call_id)
    cand = session.get(Candidate, call.candidate_id)
    src = verify_cv_file(cand)
    plan = session.get(InterviewPlanRow, call.plan_id).plan_json
    job = (session.get(Job, cand.job_id) or Job()).parsed_json or {}
    cv = cand.cv_json or {}
    answers = {a.question_id: a for a in session.exec(select(Answer).where(Answer.call_id == call_id)).all()
               if a.kind == "answer" and (a.summary or a.quote)}
    if not answers:
        return None
    call_day = (call.ended_at or call.started_at).strftime("%d.%m.%Y") if (call.ended_at or call.started_at) \
        else date.today().strftime("%d.%m.%Y")

    with pymupdf.open(src) as doc:
        rows = _rows(doc)
    placed, appendix = [], []
    for q in plan.get("questions") or []:
        a = answers.get(q["id"])
        if not a:
            continue
        hl = highlight_for(q, cv, plan)
        topic = hl.get("label") or TOPICS.get(q.get("source"), "Added")
        add = Addition(label=f"Added in the call - {topic}", text=(a.summary or a.quote).strip())
        groups = [_find_rows(rows, g) for g in hl["groups"]]
        groups = [g for g in groups if g]
        if not groups:  # not in the CV: pale italics at the end, topic + answer
            req = next((r for r in (job or {}).get("requirements") or [] if r.get("id") == q.get("requirement_id")), None)
            add.label = "Asked in the call, not in the CV yet"
            add.text = f"{(req or {}).get('text') or q['question']}: {add.text}"
            add.ghost = True
            appendix.append(add)
            continue
        if q.get("source") == "gap" and len(groups) > 1:
            add.row, add.before = max(min(g) for g in groups), True  # right above the later entry
        else:
            last = max(groups[0])
            block = rows[last].block
            while last + 1 < len(rows) and rows[last + 1].block == block and rows[last + 1].page == rows[last].page:
                last += 1
            add.row = last
        placed.append(add)
    for lq in plan.get("logistics_questions") or []:
        a = answers.get(lq["id"])
        if a:
            appendix.append(Addition(label=f"Added in the call - {lq['topic'].replace('_', ' ')}",
                                     text=(a.summary or a.quote).strip()))

    data = render_updated_cv(src, placed, appendix, call_day)
    check_updated_cv(src, data, placed + appendix)
    path = updated_cv_path(cand.id)
    path.write_bytes(data)
    log.info("updated CV for candidate %s written: %s (%d additions)", cand.id, path, len(placed) + len(appendix))
    return path
