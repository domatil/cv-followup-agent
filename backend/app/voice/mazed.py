"""Mazed Percept-1 provider.

The call itself runs in a LiveKit room. The worker is
backend.app.voice.livekit_agent (python -m backend.app.voice.livekit_agent dev).
The browser loads /call/{token}/livekit and does not use this websocket.

This handler must not finish the call. A stray websocket would otherwise race
the LiveKit worker and clear a call that is still in progress.
"""
from fastapi import WebSocket

from .session import CallEngine


class MazedProvider:
    name = "mazed"
    audio = True

    async def run(self, ws: WebSocket, engine: CallEngine) -> None:
        del engine
        await ws.send_json({
            "type": "error",
            "message": "This call uses LiveKit. Start it from the call page.",
        })
        await ws.close()
