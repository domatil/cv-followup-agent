"""Grok Voice Agent API provider (wss://api.x.ai/v1/realtime, OpenAI Realtime compatible).

TODO (P2): implement once api.x.ai is reachable. Plan:
  1. open websockets.connect(f"wss://api.x.ai/v1/realtime?model={XAI_REALTIME_MODEL}",
     additional_headers={"Authorization": f"Bearer {XAI_API_KEY}"})
  2. send session.update: instructions=engine.system_prompt(), tools=VOICE_TOOLS, input/output audio pcm16,
     server VAD, input_audio_transcription enabled
  3. browser binary audio -> input_audio_buffer.append (base64)
  4. response.audio.delta -> binary to browser; transcripts -> engine.add_turn(...)
  5. response.function_call_arguments.done -> engine.handle_tool(...) -> conversation.item.create
     (function_call_output) + response.create; flush engine.outbox to the browser
  6. screen_snapshot from browser -> engine.store_snapshot/describe_snapshot -> save_visual_evidence,
     then conversation.item.create with a "[SCREEN] ..." text item
  7. on end_interview or hangup -> engine.finish()
"""
from fastapi import WebSocket

from .session import CallEngine


class GrokRealtimeProvider:
    name = "grok"
    audio = True

    async def run(self, ws: WebSocket, engine: CallEngine) -> None:
        await ws.send_json({"type": "error", "message": "Grok realtime provider not implemented yet"})
        engine.finish("technical_issue")
