"""Rule-based CV reader: PDF text -> CVExtraction, without any LLM.

Used when Grok Build has not precomputed a fixture for a CV, so every application gets an
analysis and planned questions right away. It reads sections (experience, education, skills,
languages), dates in the common formats and flags skills that have no context as vague.
Protected personal data (birth date, nationality, marital status, photo, religion, health,
children) is never extracted: those lines are dropped.
"""
from __future__ import annotations

import re

from ..schemas.cv import CVExtraction

SECTION_WORDS = {
    "experience": ["experience", "work experience", "berufserfahrung", "erfahrung", "employment"],
    "education": ["education", "ausbildung", "studium"],
    "skills": ["skills", "kenntnisse", "fähigkeiten"],
    "languages": ["languages", "sprachen"],
    "about": ["about me", "profile", "profil", "summary", "über mich"],
}
PROTECTED = re.compile(
    r"(date of birth|birth|geburt|nationality|staatsangeh|marital|familienstand|religion|children|kinder|"
    r"photo|foto|health|gesundheit|pregnan|schwanger)", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"\+?\d[\d \-/()]{7,}\d")
MONTH = r"(?:\d{4}-\d{2}|\d{1,2}/\d{4}|\d{4})"
RANGE = re.compile(rf"({MONTH})\s*(?:-|–|to|bis)\s*({MONTH}|present|heute|now|current)", re.I)
LANG_CODES = {"english": "en", "englisch": "en", "german": "de", "deutsch": "de", "czech": "cs",
              "tschechisch": "cs", "french": "fr", "französisch": "fr", "spanish": "es", "italian": "it",
              "polish": "pl", "croatian": "hr", "serbian": "sr", "slovak": "sk", "hungarian": "hu",
              "russian": "ru", "ukrainian": "uk", "turkish": "tr", "romanian": "ro"}
LEVEL_WORDS = {"native": "native", "muttersprache": "native", "fluent": "C1", "fließend": "C1",
               "business": "C1", "very good": "C1", "sehr gut": "C1", "good": "B2", "gut": "B2",
               "intermediate": "B1", "basic": "A2", "grundkenntnisse": "A2"}
VAGUE_MARKERS = re.compile(r"\b(knowledge of|experience with|worked with|familiar with|basic|good|"
                           r"various|kenntnisse in|erfahrung mit)\b", re.I)


def _norm_date(value: str) -> str | None:
    value = value.strip().lower()
    if value in {"present", "heute", "now", "current"}:
        return "present"
    if re.fullmatch(r"\d{4}-\d{2}", value):
        return value
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", value)
    if m:
        return f"{m.group(2)}-{int(m.group(1)):02d}"
    if re.fullmatch(r"\d{4}", value):
        return f"{value}-01"
    return None


def _norm_end(value: str) -> str | None:
    out = _norm_date(value)
    if out and re.fullmatch(r"\d{4}-01", out) and re.fullmatch(r"\d{4}", value.strip()):
        return f"{value.strip()}-12"  # a bare year as end means the whole year
    return out


def _section_of(line: str) -> str | None:
    low = line.strip().lower().rstrip(":")
    for name, words in SECTION_WORDS.items():
        if low in words:
            return name
    return None


def _clean_lines(text: str) -> list[str]:
    lines, pending_bullet = [], False
    for raw in text.splitlines():
        line = raw.strip()
        # Markdown CVs: headings, bold and list markers.
        line = line.lstrip("#").strip().replace("**", "").replace("__", "")
        if line.startswith(("- ", "* ")):
            line = "• " + line[2:].strip()
        if not line:
            continue
        if line in {"•", "-", "*", "·"}:
            pending_bullet = True
            continue
        if PROTECTED.search(line) and _section_of(line) is None:
            parts = [p for p in re.split(r"\s*[|·]\s*", line) if p and not PROTECTED.search(p)]
            if not parts:
                continue
            line = " | ".join(parts)
        if pending_bullet:
            line = "• " + line
            pending_bullet = False
        lines.append(line)
    return lines


def parse_cv_text(text: str) -> CVExtraction:
    lines = _clean_lines(text)
    name = lines[0] if lines else "Unknown"
    head = " ".join(lines[1:3])
    lines = [lines[0]] + [ln.replace(" · ", " | ") if i == 1 else ln for i, ln in enumerate(lines[1:], 1)] if lines else lines
    email = EMAIL.search(head)
    phone = PHONE.search(head.replace(email.group(0), "") if email else head)
    location = None
    first_part = re.split(r"\s*[|·]\s*", lines[1])[0] if len(lines) > 1 else ""
    if first_part and "@" not in first_part and not PHONE.search(first_part):
        location = first_part

    sections: dict[str, list[str]] = {k: [] for k in SECTION_WORDS}
    current = None
    for line in lines[2:]:
        sec = _section_of(line)
        if sec:
            current = sec
            continue
        if current:
            sections[current].append(line)

    experience = _experience(sections["experience"])
    education = _education(sections["education"])
    skills = _skills(sections["skills"], experience)
    languages = _languages(sections["languages"])
    vague = _vague(sections, skills)
    inconsistencies = _inconsistencies(sections["about"], experience)
    return CVExtraction.model_validate({
        "candidate": {"full_name": name, "email": email.group(0) if email else None,
                      "phone": phone.group(0).strip() if phone else None, "location": location},
        "experience": experience, "education": education, "skills": skills, "languages": languages,
        "certifications": [], "vague_claims": vague, "inconsistencies": inconsistencies,
    })


def _experience(lines: list[str]) -> list[dict]:
    out: list[dict] = []
    cur: dict | None = None
    for line in lines:
        text = line.lstrip("• ").strip()
        rng = RANGE.search(text)
        head = RANGE.sub("", text).strip(" ()|,-–") if rng else text
        is_title = not line.startswith("•") and "," in head and len(head) < 90
        if is_title and (rng or not cur or cur.get("start")):
            role, _, company = head.partition(",")
            cur = {"id": f"E{len(out) + 1}", "company": company.strip(), "role": role.strip(),
                   "start": None, "end": None, "description": "", "skills_mentioned": []}
            out.append(cur)
            if rng:
                cur["start"], cur["end"] = _norm_date(rng.group(1)), _norm_end(rng.group(2))
            continue
        if cur is not None and rng and not cur["start"] and len(text) < 40:
            cur["start"], cur["end"] = _norm_date(rng.group(1)), _norm_end(rng.group(2))
            continue
        if cur is not None:
            cur["description"] = (cur["description"] + " " + text).strip()
    return out


def _education(lines: list[str]) -> list[dict]:
    out = []
    for line in lines:
        text = line.lstrip("• ").strip()
        rng = RANGE.search(text)
        head = RANGE.sub("", text).strip(" ()|,-–")
        parts = [p.strip() for p in head.split(",") if p.strip()]
        if not parts:
            continue
        degree_field = parts[0].split(" ", 1)
        out.append({"id": f"ED{len(out) + 1}", "institution": parts[1] if len(parts) > 1 else "",
                    "degree": degree_field[0], "field": degree_field[1] if len(degree_field) > 1 else None,
                    "start": _norm_date(rng.group(1)) if rng else None,
                    "end": _norm_end(rng.group(2)) if rng else None})
    return out


def _skills(lines: list[str], experience: list[dict]) -> list[dict]:
    items: list[tuple[str, str | None]] = []
    for line in lines:
        text = line.lstrip("• ").strip()
        if ":" in text:
            name, ctx = text.split(":", 1)
            items.append((name.strip(), ctx.strip() or None))
        else:
            for part in re.split(r",\s*", text):
                part = re.sub(r"^(knowledge of|kenntnisse in)\s+", "", part.strip(), flags=re.I)
                if part:
                    items.append((part, None))
    out = []
    for name, ctx in items:
        ids = [e["id"] for e in experience if name.lower() in (e["description"] + " " + e["role"]).lower()]
        for e in experience:
            if e["id"] in ids and name not in e["skills_mentioned"]:
                e["skills_mentioned"].append(name)
        out.append({"name": name, "context": ctx, "experience_ids": ids})
    return out


def _languages(lines: list[str]) -> list[dict]:
    out = []
    for line in lines:
        text = line.lstrip("• ").strip()
        if ":" not in text:
            continue
        lang, level = (p.strip() for p in text.split(":", 1))
        code = lang.lower() if len(lang) == 2 else LANG_CODES.get(lang.lower(), lang.lower()[:2])
        lvl = level
        for word, mapped in LEVEL_WORDS.items():
            if word in level.lower():
                lvl = mapped if not re.search(r"\b[ABC][12]\b", level) else level
                break
        out.append({"language": code, "stated_level": lvl})
    return out


def _vague(sections: dict[str, list[str]], skills: list[dict]) -> list[dict]:
    out, seen = [], set()
    for skill in skills:
        if skill["context"] is None and not skill["experience_ids"]:
            key = skill["name"].lower()
            if key in seen or key in {"teamwork", "communication", "ms office"}:
                continue
            seen.add(key)
            out.append({"id": f"V{len(out) + 1}", "text": skill["name"],
                        "why_unclear": "Listed without project, duration or level"})
    for line in sections["experience"]:
        text = line.lstrip("• ").strip()
        if line.startswith("•") and VAGUE_MARKERS.search(text) and text.lower() not in seen:
            seen.add(text.lower())
            out.append({"id": f"V{len(out) + 1}", "text": text,
                        "why_unclear": "No concrete project, tool or result given"})
    return out[:4]


def _months(start: str | None, end: str | None) -> int:
    if not start:
        return 0
    from datetime import date

    def idx(v: str) -> int:
        if v == "present":
            t = date.today()
            return t.year * 12 + t.month
        y, m = v.split("-")
        return int(y) * 12 + int(m)
    return max(0, idx(end or start) - idx(start) + 1)


def _inconsistencies(about: list[str], experience: list[dict]) -> list[dict]:
    text = " ".join(about)
    m = re.search(r"(\d+)\+?\s*(?:years|jahre)", text, re.I)
    if not m or not experience:
        return []
    claimed = int(m.group(1))
    total = sum(_months(e["start"], e["end"]) for e in experience) / 12
    if total and claimed - total >= 1:
        return [{"id": "I1", "refs": [e["id"] for e in experience],
                 "description": f"Profile states {claimed} years of experience; the listed roles add up to "
                                f"about {total:.0f} years."}]
    return []
