"""Rule-based job posting reader. No LLM call.

Used for every posting that is not the exact demo posting Grok Build precomputed. It reads the title,
company, requirement bullets (must and nice), required languages and logistics from the text itself, so a
chef posting and a network engineer posting give different requirements.
"""
from __future__ import annotations

import re

from ..schemas.job import JobLogistics, JobParsed, LanguageRequirement, Requirement

_BULLET_RX = re.compile(r"^\s*(?:[-*\u2022\u00b7\u2013\u25aa\u25cf]|\d{1,2}[.)])\s+(.*\S)\s*$")
_HEADING_MD_RX = re.compile(r"^\s*#{1,6}\s*(.+?)\s*#*\s*$")
_BOLD_LINE_RX = re.compile(r"^\s*\*\*(.+?)\*\*\s*:?\s*$")
_COMPANY_RX = re.compile(
    r"([A-Z\u00c4\u00d6\u00dc][\w&.,'\- ]{0,60}?\s(?:GmbH(?:\s*&\s*Co\.?\s*KG)?|AG|KG|OG|e\.\s?U\.|SE|Ltd\.?|Inc\.?|LLC))\b"
)
_LABEL_RX = {
    "company": re.compile(r"^\s*(?:company|employer|unternehmen|firma|arbeitgeber)\s*:\s*(.+)$", re.I),
    "location": re.compile(r"^\s*(?:location|standort|arbeitsort|dienstort|ort)\s*:\s*(.+)$", re.I),
    "start": re.compile(r"^\s*(?:start(?:\s*date)?|eintritt(?:sdatum)?|beginn|starttermin|ab)\s*:\s*(.+)$", re.I),
}
_CITIES = ["Wien", "Vienna", "Graz", "Linz", "Salzburg", "Innsbruck", "Klagenfurt", "Villach", "Wels",
           "St. P\u00f6lten", "Sankt P\u00f6lten", "Amstetten", "Krems", "Wiener Neustadt", "Steyr", "Dornbirn",
           "Bregenz", "Eisenstadt", "Berlin", "M\u00fcnchen", "Munich", "Hamburg", "Frankfurt", "K\u00f6ln",
           "Stuttgart", "Z\u00fcrich", "Zurich", "Basel", "Bern"]

_MUST_HEADINGS = ("must", "what you bring", "your profile", "requirement", "qualification", "you have", "you bring",
                  "who you are", "what we expect", "what we are looking for", "skills", "profil",
                  "anforderung", "das bringst du mit", "das bringen sie mit", "was du mitbringst",
                  "was sie mitbringen", "voraussetzung", "qualifikation", "wir erwarten", "kenntnisse")
_NICE_HEADINGS = ("nice to have", "nice-to-have", "plus", "bonus", "von vorteil", "w\u00fcnschenswert", "optional",
                  "ideally", "idealerweise", "would be great", "w\u00e4re toll", "gerne gesehen")
_OTHER_HEADINGS = ("offer", "benefit", "about", "your role", "your tasks", "responsibilit", "what you will do",
                   "what you'll do", "aufgaben", "wir bieten", "\u00fcber uns", "deine aufgaben", "ihre aufgaben",
                   "tasks", "contact", "kontakt", "bewerbung", "apply", "salary", "gehalt")
_NICE_INLINE = re.compile(r"\b(?:nice to have|is a plus|a plus|von vorteil|w\u00fcnschenswert|ideally|idealerweise|"
                          r"optional|preferred|bonus)\b", re.I)

_LANGS = {
    "de": r"german|deutsch", "en": r"english|englisch", "fr": r"french|franz\u00f6sisch",
    "it": r"italian|italienisch", "es": r"spanish|spanisch", "hr": r"croatian|kroatisch",
    "hu": r"hungarian|ungarisch", "cs": r"czech|tschechisch", "pl": r"polish|polnisch",
    "tr": r"turkish|t\u00fcrkisch", "sk": r"slovak|slowakisch", "sl": r"slovenian|slowenisch",
}
_LEVEL_RX = re.compile(r"\b([ABC][12])\b|(native|mother tongue|muttersprach\w*|fluent|flie\u00dfend|"
                       r"verhandlungssicher|business fluent|sehr gut\w*|very good|good|gut\w*|basic|grundkenntnisse)",
                       re.I)

_CATEGORY_RULES = [
    ("certification", r"certif|zertifi|licen[cs]e|f\u00fchrerschein|driving|schein\b|befugnis|meisterpr\u00fcfung"),
    ("education", r"degree|bachelor|master|diploma|studium|studied|abschluss|ausbildung|lehre\b|lehrabschluss|"
                  r"apprentice|matura|hak\b|htl\b|university|universit\u00e4t|fachhochschule|meister\b"),
    ("experience", r"\byears?\b|\bjahre?\b|experience|erfahrung|berufspraxis|track record|internship|praktik"),
]
_VERIFY = {
    "language": "Hold one question of the call in this language or ask where the candidate used it at work.",
    "experience": "Ask about duration, employer and own responsibility in the most relevant role.",
    "skill": "Ask for one concrete example where the candidate used this and what their own part was.",
    "education": "Ask which degree or training was completed and when.",
    "certification": "Ask which certificate or licence is held and since when.",
    "other": "Ask the candidate to describe this briefly with one concrete example.",
}
_MONTHS = {
    "jan": 1, "j\u00e4n": 1, "feb": 2, "mar": 3, "m\u00e4r": 3, "mrz": 3, "apr": 4, "may": 5, "mai": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "okt": 10, "nov": 11, "dec": 12, "dez": 12,
}


def _clean(text: str) -> str:
    text = re.sub(r"\*\*|__|`", "", text)
    return re.sub(r"\s+", " ", text).strip(" :")


def _heading(line: str) -> str | None:
    for rx in (_HEADING_MD_RX, _BOLD_LINE_RX):
        m = rx.match(line)
        if m:
            return _clean(m.group(1))
    s = line.strip()
    if s.endswith(":") and 2 < len(s) < 70 and not _BULLET_RX.match(line):
        return _clean(s[:-1])
    return None


def _section_kind(heading: str) -> str:
    low = heading.lower()
    if any(k in low for k in _NICE_HEADINGS):
        return "nice"
    if any(k in low for k in _OTHER_HEADINGS):
        return "other"
    if any(k in low for k in _MUST_HEADINGS):
        return "must"
    return "other"


def _category(text: str) -> str:
    low = text.lower()
    if any(re.search(rf"\b(?:{rx})", low) for rx in _LANGS.values()):
        return "language"
    for name, rx in _CATEGORY_RULES:
        if re.search(rx, low):
            return name
    return "skill"


def _title(lines: list[str]) -> str:
    for line in lines:
        m = _HEADING_MD_RX.match(line)
        if m:
            return _clean(m.group(1))
    for line in lines:
        if line.strip() and not _BULLET_RX.match(line):
            return _clean(line)[:120]
    return "Untitled position"


def _company(lines: list[str], text: str) -> str:
    for line in lines:
        m = _LABEL_RX["company"].match(line)
        if m:
            return _clean(m.group(1))
    m = _COMPANY_RX.search(text)
    return _clean(m.group(1)) if m else ""


def _location(lines: list[str], text: str) -> str | None:
    for line in lines:
        m = _LABEL_RX["location"].match(line)
        if m:
            return _clean(m.group(1))
    for city in _CITIES:
        if re.search(rf"\b{re.escape(city)}\b", text):
            return city
    if re.search(r"\b(?:fully remote|100\s*% remote|komplett remote)\b", text, re.I):
        return "Remote"
    return None


def _start(lines: list[str], text: str) -> str | None:
    raw = None
    for line in lines:
        m = _LABEL_RX["start"].match(line)
        if m:
            raw = _clean(m.group(1))
            break
    if raw is None:
        m = re.search(r"\b(ab sofort|immediately|asap|as soon as possible)\b", text, re.I)
        if m:
            return m.group(1)
        return None
    m = re.search(r"\b(\d{1,2})[./](\d{4})\b", raw)
    if m and 1 <= int(m.group(1)) <= 12:
        return f"{m.group(2)}-{int(m.group(1)):02d}"
    m = re.search(r"([A-Za-z\u00e4\u00f6\u00fc\u00c4\u00d6\u00dc]{3,})\.?\s+(\d{4})", raw)
    if m and m.group(1)[:3].lower() in _MONTHS:
        return f"{m.group(2)}-{_MONTHS[m.group(1)[:3].lower()]:02d}"
    return raw


def _languages(requirements: list[str], text: str) -> list[LanguageRequirement]:
    found: dict[str, str | None] = {}
    sources = requirements or [text]
    for src in sources:
        for code, rx in _LANGS.items():
            m = re.search(rf"\b(?:{rx})\w*", src, re.I)
            if not m or code in found:
                continue
            level = _LEVEL_RX.search(src[m.start():m.start() + 80]) or _LEVEL_RX.search(src)
            found[code] = (level.group(1) or level.group(2)) if level else None
    return [LanguageRequirement(language=code, level=level) for code, level in found.items()]


def parse_job_text(text: str) -> JobParsed:
    lines = [line.rstrip() for line in (text or "").splitlines()]
    title = _title(lines)
    company = _company(lines, text)

    must: list[str] = []
    nice: list[str] = []
    summary_parts: list[str] = []
    section = None
    saw_requirement_heading = False
    loose_bullets: list[str] = []
    for line in lines:
        head = _heading(line)
        if head is not None:
            if _clean(head) == title:
                continue
            section = _section_kind(head)
            saw_requirement_heading = saw_requirement_heading or section in {"must", "nice"}
            continue
        bullet = _BULLET_RX.match(line)
        if bullet:
            item = _clean(bullet.group(1))
            if len(item) < 3:
                continue
            if section == "must":
                (nice if _NICE_INLINE.search(item) else must).append(item)
            elif section == "nice":
                nice.append(item)
            elif section is None:
                loose_bullets.append(item)
            continue
        if line.strip() and section in {None, "other"} and len(" ".join(summary_parts)) < 280:
            cleaned = _clean(line)
            if len(cleaned) > 40 and cleaned != title:
                summary_parts.append(cleaned)

    if not saw_requirement_heading:
        # No requirement section: keep bullets that read like requirements.
        for item in loose_bullets:
            if _category(item) != "skill" or re.search(r"\b(?:knowledge|kenntnis|experience|erfahrung)\b", item, re.I):
                (nice if _NICE_INLINE.search(item) else must).append(item)

    requirements: list[Requirement] = []
    for kind, items in (("must", must), ("nice", nice)):
        for item in items[:12]:
            category = _category(item)
            requirements.append(Requirement(
                id=f"R{len(requirements) + 1}", text=item[:200], type=kind, category=category,
                how_to_verify=_VERIFY[category],
            ))

    low = text.lower()
    hours = re.search(r"(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:hours?|h|std\.?|stunden|wochenstunden)\b", text, re.I)
    if re.search(r"\b(?:part[- ]time|teilzeit)\b", low):
        employment = "part_time"
    elif re.search(r"\b(?:internship|praktikum|intern)\b", low):
        employment = "internship"
    elif re.search(r"\b(?:freelance|freiberuf\w*|freie[rn]? mitarbeit\w*)\b", low):
        employment = "freelance"
    elif re.search(r"\b(?:full[- ]time|vollzeit)\b", low):
        employment = "full_time"
    else:
        employment = None
    if "hybrid" in low:
        work_format = "hybrid"
    elif re.search(r"\b(?:fully remote|remote only|100\s*% remote|komplett remote|home ?office only)\b", low):
        work_format = "remote"
    elif re.search(r"\b(?:on[- ]?site|vor ort|im b\u00fcro|in the office)\b", low):
        work_format = "onsite"
    else:
        work_format = None
    other = [_clean(line) for line in lines
             if re.search(r"(?:\u20ac|\beur\b|gehalt|salary|brutto|gross|kollektivvertrag)", line, re.I)
             and len(_clean(line)) < 200][:3]

    location = _location(lines, text)
    return JobParsed(
        title=title,
        company=company,
        location=location,
        summary=" ".join(summary_parts)[:400] or title,
        requirements=requirements,
        logistics=JobLogistics(
            start_date=_start(lines, text),
            hours_per_week=float(hours.group(1).replace(",", ".")) if hours else None,
            employment_type=employment,
            work_format=work_format,
            location=location,
            required_languages=_languages([r.text for r in requirements if r.category == "language"], text),
            other=other,
        ),
    )
