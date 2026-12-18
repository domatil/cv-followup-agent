"""Load precomputed fixtures written by Grok Build."""
import json
import re
import unicodedata
from pathlib import Path

from ..config import ROOT

FIXTURES = ROOT / "fixtures"


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def load(kind: str, key: str | None = None) -> dict | list | None:
    path = FIXTURES / kind / f"{key}.json" if key else FIXTURES / f"{kind}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def keys(kind: str) -> list[str]:
    folder = FIXTURES / kind
    return sorted(p.stem for p in folder.glob("*.json")) if folder.exists() else []


def _norm(text: str) -> str:
    """Lower case, umlauts and accents folded, punctuation and extra spaces removed."""
    s = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9@.+ ]+", " ", s)).strip()


def _head_lines(text: str, n: int = 3) -> list[str]:
    return [_norm(line) for line in (text or "").splitlines() if _norm(line)][:n]


def cv_fixture_matches(key: str, text: str) -> bool:
    """True only if this CV text is the document the fixture was made from.

    A name somewhere in the text is not enough (a CV can name someone as a reference). The fixture's
    full name must be the CV's own name in its first lines, and its email and at least one employer
    must appear as well.
    """
    data = load("cv", key)
    if not isinstance(data, dict):
        return False
    person = data.get("candidate") or {}
    name = _norm(person.get("full_name") or key.replace("_", " "))
    if not name or not any(line == name or line.startswith(name + " ") for line in _head_lines(text)):
        return False
    body = _norm(text)
    email = _norm(person.get("email") or "")
    if email and email not in body:
        return False
    employers = [_norm(e.get("company") or "") for e in data.get("experience") or [] if e.get("company")]
    if employers and not any(emp and emp in body for emp in employers):
        return False
    return True


def key_for_text(kind: str, text: str) -> str | None:
    """The fixture made from exactly this document, or None."""
    if kind != "cv":
        raise ValueError(f"no document matcher for fixture kind {kind}")
    for k in keys(kind):
        if cv_fixture_matches(k, text):
            return k
    return None


def job_fixture_matches(text: str) -> bool:
    """True only if the posting is the one fixtures/job_parsed.json was made from.

    Title, company and at least 80 % of the requirement texts must appear in the posting.
    """
    data = load("job_parsed")
    if not isinstance(data, dict):
        return False
    body = _norm(text)
    title, company = _norm(data.get("title") or ""), _norm(data.get("company") or "")
    if not title or title not in body or (company and company not in body):
        return False
    reqs = [_norm(r.get("text") or "") for r in data.get("requirements") or []]
    if not reqs:
        return True
    hits = sum(1 for r in reqs if r and r in body)
    return hits >= 0.8 * len(reqs)


def plan_key_for_cv(full_name: str, email: str | None, companies: list[str]) -> str | None:
    """Plan fixture key, only when this CV is the same person and document the fixture was made from."""
    key = slugify(full_name or "")
    if not key or load("plan", key) is None:
        return None
    data = load("cv", key)
    if not isinstance(data, dict):
        return None
    person = data.get("candidate") or {}
    if _norm(person.get("full_name") or "") != _norm(full_name):
        return None
    if _norm(person.get("email") or "") != _norm(email or ""):
        return None
    fixture_companies = {_norm(e.get("company") or "") for e in data.get("experience") or []}
    if fixture_companies and not fixture_companies & {_norm(c) for c in companies}:
        return None
    return key
