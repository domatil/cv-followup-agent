"""Voice layer: transcript format and the tools the voice agent can call."""
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class TranscriptTurn(BaseModel):
    turn_id: str
    speaker: Literal["agent", "candidate"]
    text: str
    lang: str | None = None
    t_start: float | None = None
    t_end: float | None = None


class SaveAnswerArgs(BaseModel):
    question_id: str
    summary: str
    quote: str
    language: Literal["en", "de"] = "en"


class SwitchLanguageArgs(BaseModel):
    lang: Literal["en", "de"]


class RequestScreenShareArgs(BaseModel):
    question_id: str


class SaveVisualEvidenceArgs(BaseModel):
    question_id: str
    description: str
    visible_items: list[str] = []


class NoteCvDifferenceArgs(BaseModel):
    requirement_id: str | None = None
    topic: str
    cv_says: str
    candidate_said: str
    quote: str


class SaveLogisticsArgs(BaseModel):
    earliest_start_text: str | None = None
    earliest_start_date: str | None = Field(default=None, description="YYYY-MM-DD")
    hours_per_week: float | None = None
    work_format_note: str | None = None

    @field_validator("earliest_start_date")
    @classmethod
    def _iso_date(cls, value: str | None) -> str | None:
        if value is None or not str(value).strip():
            return None
        text = str(value).strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            raise ValueError("earliest_start_date must be YYYY-MM-DD")
        date.fromisoformat(text)
        return text


class EndInterviewArgs(BaseModel):
    reason: Literal["completed", "candidate_request", "no_consent", "time_limit", "technical_issue", "wrong_person"]


def _fn(name: str, description: str, model: type[BaseModel]) -> dict:
    schema = model.model_json_schema()
    schema.pop("title", None)
    for p in schema.get("properties", {}).values():
        p.pop("title", None)
    return {"type": "function", "name": name, "description": description, "parameters": schema}


# Realtime-style tool definitions (flat). For chat.completions wrap as {"type":"function","function":{...}}.
VOICE_TOOLS: list[dict] = [
    _fn(
        "save_answer",
        "Save the candidate's answer to one plan question. summary: neutral facts only, no judgement. "
        "quote: the candidate's own words, verbatim.",
        SaveAnswerArgs,
    ),
    _fn("switch_language", "Switch the conversation language.", SwitchLanguageArgs),
    _fn(
        "request_screen_share",
        "Ask the browser to show the screen share button for a show-and-tell question.",
        RequestScreenShareArgs,
    ),
    _fn(
        "save_visual_evidence",
        "Save a neutral description of what is visible on the shared screen (content only, never people or faces).",
        SaveVisualEvidenceArgs,
    ),
    _fn(
        "note_cv_difference",
        "Record a factual difference between the CV and what the candidate said. "
        "cv_says is the CV wording. candidate_said is the candidate's account. "
        "quote is the candidate's own words, verbatim. No judgement.",
        NoteCvDifferenceArgs,
    ),
    _fn(
        "save_logistics",
        "Save logistics the candidate stated: earliest start, hours per week, and work format. "
        "earliest_start_date is YYYY-MM-DD when a calendar date was stated, otherwise null.",
        SaveLogisticsArgs,
    ),
    _fn("end_interview", "End the call.", EndInterviewArgs),
]


def chat_tools() -> list[dict]:
    return [
        {"type": "function", "function": {k: v for k, v in t.items() if k != "type"}} for t in VOICE_TOOLS
    ]
