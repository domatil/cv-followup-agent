"""Mazed Percept-1 provider (conversational audio + vision).

TODO (P2): implement once we have the Percept-1 API docs (percept.mazed.ai) and the network allows it.
Same contract as the other providers: use engine.system_prompt(), engine.handle_tool(), engine.add_turn(),
engine.outbox for browser control events, and engine.finish() at the end. If Percept-1 sees the shared
screen natively, call engine.handle_tool("save_visual_evidence", ...) from its output instead of
engine.describe_snapshot().
"""
from fastapi import WebSocket

from .session import CallEngine


class MazedProvider:
    name = "mazed"
    audio = True

    async def run(self, ws: WebSocket, engine: CallEngine) -> None:
        await ws.send_json({"type": "error", "message": "Mazed provider not implemented yet"})
        engine.finish("technical_issue")
