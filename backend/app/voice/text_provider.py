"""Text provider: the browser does speech-to-text and text-to-speech (Web Speech API) or the
candidate types. The server runs a scripted interviewer that walks through the plan.
This is the browser fallback when Percept-1 is not used. It does not call an LLM.
The call is audio only.
"""
import logging
import re
import time

from fastapi import WebSocket, WebSocketDisconnect

from ..agents import tracing
from .session import CallEngine

log = logging.getLogger(__name__)
MAX_CALL_SECONDS = 7 * 60
_DECLINE_RX = re.compile(
    r"\b(?:no|nope|nah|nein|n\u00f6)\b(?!\s+(?:problem|worries|issue))"
    r"|\b(?:do not|don't|dont|doesn't|won't|cannot|can't|not)\s+(?:\w+\s+){0,2}"
    r"(?:consent|agree|okay|ok|fine|want|like|comfortable|happy|accept)"
    r"|\bnot\s+(?:okay|ok|fine)\b|\brather not\b|\bi refuse\b|\bdecline\b|\bwithdraw\b"
    r"|\b(?:stimme|stimm)\s+(?:dem\s+)?nicht\s+zu\b|\bnicht\s+einverstanden\b|\blieber nicht\b"
    r"|\bm\u00f6chte\s+(?:das\s+)?nicht\b|\bwill\s+(?:das\s+)?nicht\b|\bkeine\s+(?:aufnahme|einwilligung|zustimmung)\b",
    re.IGNORECASE,
)
_AGREE_RX = re.compile(
    r"\b(?:yes|yeah|yep|yup|sure|okay|ok|fine|alright|all right|of course|go ahead|i agree|i consent|"
    r"no problem|no worries|ja|jo|passt|gerne|gern|einverstanden|klar|natürlich|kein problem|okay f\u00fcr mich)\b",
    re.IGNORECASE,
)
_UNSURE_RX = re.compile(
    r"\b(?:not sure|unsure|don't know|do not know|dont know|maybe|perhaps|wei\u00df nicht|weiss nicht|"
    r"nicht sicher|vielleicht)\b",
    re.IGNORECASE,
)
CONSENT_RETRY = ("Sorry, I need a clear answer before we start. Is it okay that this call is recorded and "
                 "transcribed for our HR team? Please say yes or no.")
NO_CONSENT_GOODBYE = "No problem, we will not continue the call. Thank you for your time. Goodbye!"


def consent_answer(text: str) -> str:
    """"no", "yes" or "unclear". Any refusal wins over a yes in the same answer."""
    clean = (text or "").strip().lower()
    if _DECLINE_RX.search(clean):
        return "no"
    if _UNSURE_RX.search(clean):
        return "unclear"
    if _AGREE_RX.search(clean):
        return "yes"
    return "unclear"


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
            except WebSocketDisconnect:
                engine.end_reason = engine.end_reason or "technical_issue"
            finally:
                engine.finish()
                try:
                    await ws.send_json({"type": "ended", "reason": engine.end_reason})
                except Exception:
                    pass

    async def _say(self, ws: WebSocket, engine: CallEngine, text: str | None) -> None:
        while not engine.outbox.empty():  # control events first (language switch)
            await ws.send_json(engine.outbox.get_nowait())
        if text:
            engine.add_turn("agent", text)
            await ws.send_json({"type": "agent_text", "text": text, "lang": engine.lang})


class ScriptedInterviewer:
    """Deterministic interviewer: asks the plan questions in order."""

    def __init__(self, engine: CallEngine):
        self.engine = engine
        self.items = engine.questions_in_order()
        self.idx = -1  # -1 = waiting for consent
        self.consent_asks = 1

    async def start(self) -> str:
        return f"{self.engine.plan.opening} {self.engine.plan.consent_question}"

    async def reply(self, text: str) -> str:
        e = self.engine
        if self.idx == -1:
            answer = consent_answer(text)
            if answer == "unclear" and self.consent_asks < 2:
                self.consent_asks += 1
                return CONSENT_RETRY
            if answer != "yes":
                # A refusal, or no clear yes after asking twice: nothing is recorded as an answer.
                e.handle_tool("end_interview", {"reason": "no_consent"})
                return NO_CONSENT_GOODBYE
        else:
            q = self.items[self.idx]
            e.handle_tool("save_answer", {"question_id": q["id"], "summary": text[:300], "quote": text,
                                          "language": e.lang})
            if q["id"] == "L1":
                e.handle_tool("save_logistics", {"earliest_start_text": text})
        self.idx += 1
        if self.idx >= len(self.items):
            e.handle_tool("show_cv_passage", {"question_id": "END"})
            if e.lang != "en":
                e.handle_tool("switch_language", {"lang": "en"})
            e.handle_tool("end_interview", {"reason": "completed"})
            return f"Thank you. {self._summary_line()} {e.plan.closing}"
        return self._ask(self.items[self.idx])

    def _summary_line(self) -> str:
        n = sum(1 for q in self.engine.plan.questions if q.id in self.engine.answers)
        return (f"Here is a short summary: you clarified {n} points from your CV and answered the logistics "
                "questions. You can read everything I noted for the HR team on your screen now.")

    def _ask(self, q: dict) -> str:
        e = self.engine
        parts = ["Thank you." if e.lang == "en" else "Danke."]
        lc = e.plan.language_check
        if q.get("language", "en") != e.lang:
            e.handle_tool("switch_language", {"lang": q["language"]})
            if lc and q["id"] == lc.switch_before_question_id:
                parts.append(lc.transition_line)
            elif q.get("language", "en") == "en":
                parts.append("Let's continue in English.")
        e.handle_tool("show_cv_passage", {"question_id": q["id"]})
        parts.append(q["question"])
        return " ".join(parts)
