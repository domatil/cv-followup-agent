"""Text provider: the browser does speech-to-text and text-to-speech (Web Speech API) or the
candidate types. The server runs a scripted interviewer that walks through the plan.
This is the browser fallback when Percept-1 is not used. It does not call an LLM.
"""
import asyncio
import logging
import time

from fastapi import WebSocket, WebSocketDisconnect

from ..agents import tracing
from .session import CallEngine

log = logging.getLogger(__name__)
MAX_CALL_SECONDS = 7 * 60
NEGATIVE = {"no", "nope", "nein", "not okay", "not ok", "i don't agree", "lieber nicht"}


class TextProvider:
    name = "text"
    audio = False

    async def run(self, ws: WebSocket, engine: CallEngine) -> None:
        interviewer = ScriptedInterviewer(engine)
        started = time.monotonic()
        with tracing.span_in_trace(engine.trace_id, "voice_call", as_type="agent", session_id=engine.session_id,
                                   trace_name="voice_call", input={"call_id": engine.call_id, "provider": "text"}):
            try:
                await ws.receive_json()  # {"type": "start"}
                engine.mark_started()
                await self._say(ws, engine, await interviewer.start())
                while not engine.ended:
                    msg = await ws.receive_json()
                    kind = msg.get("type")
                    if kind == "hangup":
                        engine.end_reason = engine.end_reason or "candidate_request"
                        break
                    if kind == "candidate_text" and msg.get("text", "").strip():
                        engine.add_turn("candidate", msg["text"], msg.get("lang"))
                        if time.monotonic() - started > MAX_CALL_SECONDS:
                            engine.end_reason = "time_limit"
                            await self._say(ws, engine, engine.plan.closing)
                            break
                        await self._say(ws, engine, await interviewer.reply(msg["text"]))
                    elif kind == "screen_snapshot":
                        await self._snapshot(ws, engine, interviewer, msg)
                    elif kind == "screen_share_declined":
                        engine.pending_show = None
            except WebSocketDisconnect:
                engine.end_reason = engine.end_reason or "technical_issue"
            finally:
                engine.finish()
                try:
                    await ws.send_json({"type": "ended", "reason": engine.end_reason})
                except Exception:
                    pass

    async def _say(self, ws: WebSocket, engine: CallEngine, text: str | None) -> None:
        while not engine.outbox.empty():  # control events first (language switch, screen share)
            await ws.send_json(engine.outbox.get_nowait())
        if text:
            engine.add_turn("agent", text)
            await ws.send_json({"type": "agent_text", "text": text, "lang": engine.lang})

    async def _snapshot(self, ws, engine: CallEngine, interviewer, msg: dict) -> None:
        qid = msg.get("question_id") or engine.pending_show or "screen"
        engine.store_snapshot(qid, msg["image"])
        description = await asyncio.to_thread(engine.describe_snapshot, qid, msg["image"])
        engine.handle_tool("save_visual_evidence", {"question_id": qid, "description": description})
        engine.pending_show = None
        await ws.send_json({"type": "screen_received", "question_id": qid, "description": description})
        interviewer.note_screen(qid, description)


class ScriptedInterviewer:
    """Deterministic interviewer: asks the plan questions in order."""

    def __init__(self, engine: CallEngine):
        self.engine = engine
        self.items = engine.questions_in_order()
        self.idx = -1  # -1 = waiting for consent

    async def start(self) -> str:
        return f"{self.engine.plan.opening} {self.engine.plan.consent_question}"

    def note_screen(self, qid: str, description: str) -> None:
        pass

    async def reply(self, text: str) -> str:
        e = self.engine
        if self.idx == -1:
            if text.strip().lower().strip(".! ") in NEGATIVE:
                e.handle_tool("end_interview", {"reason": "no_consent"})
                return "No problem, thank you for your time. Goodbye!"
        else:
            q = self.items[self.idx]
            e.handle_tool("save_answer", {"question_id": q["id"], "summary": text[:300], "quote": text,
                                          "language": e.lang})
            if q["id"] == "L1":
                e.handle_tool("save_logistics", {"earliest_start_text": text})
        self.idx += 1
        if self.idx >= len(self.items):
            if e.lang != "en":
                e.handle_tool("switch_language", {"lang": "en"})
            e.handle_tool("end_interview", {"reason": "completed"})
            return e.plan.closing
        return self._ask(self.items[self.idx])

    def _ask(self, q: dict) -> str:
        e = self.engine
        parts = ["Thank you." if e.lang == "en" else "Danke."]
        lc = e.plan.language_check
        if q.get("language", "en") != e.lang:
            e.handle_tool("switch_language", {"lang": q["language"]})
            if lc and q["id"] == lc.switch_before_question_id:
                parts.append(lc.transition_line)
        parts.append(q["question"])
        if q.get("show_request"):
            e.handle_tool("request_screen_share", {"question_id": q["id"]})
            parts.append(q["show_request"]["prompt"])
        return " ".join(parts)
