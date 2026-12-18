"""The call is audio only. These checks name the removed screen-share pieces."""
import json

import jwt
from fastapi.testclient import TestClient

from backend.app.config import ROOT, get_settings
from backend.app.main import app
from backend.app.schemas.voice import VOICE_TOOLS
from seed.seed import main as seed

FAKE_SECRET = "test-secret-test-secret-test-secret"


def test_voice_tools_have_no_screen_or_visual_tool():
    names = {tool["name"] for tool in VOICE_TOOLS}
    blob = json.dumps(VOICE_TOOLS)
    assert "request_screen_share" not in names
    assert "save_visual_evidence" not in names
    assert "screen_share" not in blob
    assert "visual_evidence" not in blob
    assert "getDisplayMedia" not in blob


def test_plan_fixtures_have_no_show_request():
    files = list((ROOT / "fixtures" / "plan").glob("*.json"))
    assert files
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert "show_request" not in text


def test_livekit_token_is_microphone_only_and_snapshot_is_gone(monkeypatch):
    monkeypatch.setenv("MAZED_API_KEY", "mzd_test_key_not_real")
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "test-key")
    monkeypatch.setenv("LIVEKIT_API_SECRET", FAKE_SECRET)
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            seed(reset=True)
            sofia = next(c for c in client.get("/jobs/1/candidates").json() if c["name"] == "Sofia Marin")
            token = client.post(f"/candidates/{sofia['id']}/calls").json()["link"].rsplit("/", 1)[-1]
            issued = client.get(f"/call/{token}/livekit")
            assert issued.status_code == 200
            claims = jwt.decode(issued.json()["token"], FAKE_SECRET, algorithms=["HS256"])
            sources = claims["video"]["canPublishSources"]
            assert sources == ["microphone"]
            assert "screen_share" not in sources
            shot = client.post(f"/call/{token}/snapshot", json={"image": "data:image/jpeg;base64,aa"})
            assert shot.status_code == 404
            script = (ROOT / "backend" / "app" / "static" / "call" / "call.js").read_text()
            assert "getDisplayMedia" not in script
            assert "screen_share" not in script
            assert "snapshot" not in script
    finally:
        get_settings.cache_clear()
