from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # Any OpenAI-compatible chat API. Default: Grok. LLM_* wins, XAI_* is accepted as an alias.
    llm_api_key: str = Field("", validation_alias=AliasChoices("LLM_API_KEY", "XAI_API_KEY"))
    llm_base_url: str = Field("https://api.x.ai/v1", validation_alias=AliasChoices("LLM_BASE_URL", "XAI_BASE_URL"))
    llm_model: str = Field("grok-4", validation_alias=AliasChoices("LLM_MODEL", "XAI_MODEL"))
    llm_vision_model: str = Field("", validation_alias=AliasChoices("LLM_VISION_MODEL", "XAI_VISION_MODEL"))
    xai_realtime_model: str = "grok-voice"

    llm_mode: str = "mock"  # live | mock

    voice_provider: str = "text"  # mazed | grok | text
    mazed_api_key: str = ""
    mazed_base_url: str = ""

    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    company_name: str = "Praterwerk GmbH"
    public_base_url: str = "http://localhost:8000"
    database_url: str = f"sqlite:///{ROOT / 'data' / 'app.db'}"

    @property
    def langfuse_enabled(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key)

    @property
    def is_mock(self) -> bool:
        return self.llm_mode == "mock" or not self.llm_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
