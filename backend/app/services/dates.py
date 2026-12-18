"""Deterministic gap detection from CV dates (more reliable than asking the LLM)."""
from datetime import date

from ..schemas.cv import CVExtraction, Gap

MIN_GAP_MONTHS = 3


def _to_index(value: str | None, today: date) -> int | None:
    """YYYY-MM / YYYY / 'present' -> month index (year*12 + month-1)."""
    if not value:
        return None
    v = value.strip().lower()
    if v in {"present", "now", "current", "heute", "laufend"}:
        return today.year * 12 + today.month - 1
    try:
        parts = v.replace("/", "-").split("-")
        year = int(parts[0])
        month = int(parts[1]) if len(parts) > 1 else 1
        return year * 12 + month - 1
    except (ValueError, IndexError):
        return None


def _fmt(idx: int) -> str:
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


def find_gaps(cv: CVExtraction, today: date | None = None, min_months: int = MIN_GAP_MONTHS) -> list[Gap]:
    today = today or date.today()
    now = today.year * 12 + today.month - 1
    intervals: list[tuple[int, int, str]] = []
    for entry in [*cv.experience, *cv.education]:
        start = _to_index(entry.start, today)
        end = _to_index(entry.end, today) if entry.end else None
        if start is None:
            continue
        if end is None:
            end = start  # unknown end: treat as single month
        intervals.append((start, max(start, end), entry.id))
    if not intervals:
        return []

    intervals.sort()
    gaps: list[Gap] = []
    cur_end, cur_id = intervals[0][1], intervals[0][2]
    for start, end, eid in intervals[1:]:
        missing = start - cur_end - 1
        if missing >= min_months:
            gaps.append(
                Gap(id=f"G{len(gaps) + 1}", start=_fmt(cur_end + 1), end=_fmt(start - 1),
                    months=missing, after=cur_id, before=eid)
            )
        if end > cur_end:
            cur_end, cur_id = end, eid

    trailing = now - cur_end
    if trailing >= min_months:
        gaps.append(Gap(id=f"G{len(gaps) + 1}", start=_fmt(cur_end + 1), end="present",
                        months=trailing, after=cur_id, before=None))
    return gaps
