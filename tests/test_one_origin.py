"""One browser origin: call links default to the Terminal, and the UI does not call port 8000."""
from pathlib import Path

from backend.app.config import Settings

ROOT = Path(__file__).resolve().parents[1]


def test_public_base_url_default_is_terminal(monkeypatch):
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)
    assert Settings.model_fields["public_base_url"].default == "http://localhost:4317"
    settings = Settings(_env_file=None)
    assert settings.public_base_url == "http://localhost:4317"


def test_web_src_does_not_mention_backend_port():
    root = ROOT / "web" / "src"
    hits = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if ":8000" in text:
            hits.append(str(path.relative_to(ROOT)))
    assert hits == []
