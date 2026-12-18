from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # Precomputed fixtures are the only analysis mode. "mock" is the previous name.
    # The app does not call an LLM API. Grok Build writes fixtures/*.json.
    llm_mode: str = "precomputed"

    # Optional: an OpenAI-compatible API (e.g. xAI Grok) reads CVs and plans questions when no
    # Grok Build fixture exists. Empty key = rule-based analysis, no LLM call at all.
    analysis_api_key: str = ""
    analysis_base_url: str = "https://api.x.ai/v1"
    analysis_model: str = "grok-4"

    voice_provider: str = "text"  # mazed | grok | text
    mazed_api_key: str = ""
    mazed_base_url: str = ""
    livekit_url: str = ""
    livekit_api_key: str = ""
    livekit_api_secret: str = ""

    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    company_name: str = "Praterwerk GmbH"
    public_base_url: str = "http://localhost:4317"
    database_url: str = f"sqlite:///{ROOT / 'data' / 'app.db'}"

    # Kept for the unfinished Grok realtime provider. Not used for analysis.
    xai_realtime_model: str = "grok-voice"

    @property
    def langfuse_enabled(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key)

    @property
    def is_precomputed(self) -> bool:
        """True for every configured mode.

        Precomputed fixtures are the only analysis path. "mock" is the previous
        name of this mode. "live" is ignored because the app does not call an LLM.
        """
        return True

    @property
    def is_mock(self) -> bool:
        """Alias of is_precomputed."""
        return self.is_precomputed

    def missing_livekit_keys(self) -> list[str]:
        """Names of the LiveKit and Mazed settings that are empty.

        Values are never included. A missing name means the call cannot start.
        """
        named = (
            ("MAZED_API_KEY", self.mazed_api_key),
            ("LIVEKIT_URL", self.livekit_url),
            ("LIVEKIT_API_KEY", self.livekit_api_key),
            ("LIVEKIT_API_SECRET", self.livekit_api_secret),
        )
        return [name for name, value in named if not str(value).strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
