"""Load hand-written fixtures. Used by mock mode and as frontend test data."""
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


def key_for_text(kind: str, text: str) -> str | None:
    """Find the fixture whose name (from the file name) appears in the text."""
    low = text.lower()
    for k in keys(kind):
        if all(part in low for part in k.split("_")):
            return k
    return None
