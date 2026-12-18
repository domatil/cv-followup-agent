"""Voice provider interface. Swap providers via VOICE_PROVIDER (text | grok | mazed).

A provider drives one call. It talks to the browser over the call WebSocket and to the
CallEngine (session.py), which owns the plan, the tools, the transcript and persistence.

Browser -> server messages (JSON):
  {"type": "start"}
  {"type": "candidate_text", "text": "...", "lang": "en"}      # typed or browser speech-to-text
  {"type": "screen_snapshot", "question_id": "Q3", "image": "data:image/jpeg;base64,..."}
  {"type": "screen_share_declined", "question_id": "Q3"}
  {"type": "hangup"}
  binary frames: raw audio (audio providers only, PCM16 24kHz mono)

Server -> browser messages (JSON):
  {"type": "agent_text", "text": "...", "lang": "en"}          # browser may speak it (speechSynthesis)
  {"type": "candidate_transcript", "text": "..."}              # audio providers: what the candidate said
  {"type": "switch_language", "lang": "de"}
  {"type": "request_screen_share", "question_id": "Q3", "prompt": "..."}
  {"type": "ended", "reason": "completed"}
  {"type": "error", "message": "..."}
  binary frames: agent audio (audio providers only)
"""
from typing import Protocol

from fastapi import WebSocket

from .session import CallEngine


class VoiceProvider(Protocol):
    name: str
    audio: bool  # True if audio flows through the server, False if the browser does STT/TTS

    async def run(self, ws: WebSocket, engine: CallEngine) -> None:
        """Run the call until it ends. Must call engine.finish(reason) at the end."""
        ...


def get_provider(name: str) -> VoiceProvider:
    if name == "grok":
        from .grok_realtime import GrokRealtimeProvider

        return GrokRealtimeProvider()
    if name == "mazed":
        from .mazed import MazedProvider

        return MazedProvider()
    from .text_provider import TextProvider

    return TextProvider()
