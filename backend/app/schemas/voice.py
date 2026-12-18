"""Voice layer: transcript format and the tools the voice agent can call."""
from typing import Literal

from pydantic import BaseModel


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
    _fn("end_interview", "End the call.", EndInterviewArgs),
]


def chat_tools() -> list[dict]:
    return [
        {"type": "function", "function": {k: v for k, v in t.items() if k != "type"}} for t in VOICE_TOOLS
    ]
