"""CallEngine: provider-independent state of one call.

Owns the plan, the system prompt for LLM voice agents, the tool handlers (save_answer,
note_cv_difference, save_logistics, switch_language, request_screen_share,
save_visual_evidence, end_interview), the transcript, persistence and the hand-off to the
profile builder.
"""
import asyncio
import base64
import json
import logging
import re
import threading
from pathlib import Path

from sqlmodel import Session

from ..agents import tracing
from ..config import ROOT
from ..db import engine as db_engine
from ..models import Answer, Call, Candidate, InterviewPlanRow, Job
from ..schemas.plan import InterviewPlan
from ..schemas.voice import (EndInterviewArgs, NoteCvDifferenceArgs, RequestScreenShareArgs, SaveAnswerArgs,
                             SaveLogisticsArgs, SaveVisualEvidenceArgs, SwitchLanguageArgs, TranscriptTurn)
from ..services import pipeline

log = logging.getLogger(__name__)
SNAPSHOTS = ROOT / "data" / "snapshots"

SYSTEM_PROMPT = """You are a friendly, neutral AI assistant calling a job candidate on behalf of {company}.
Your only task is to clarify facts from the candidate's CV using the interview plan below. You do not decide anything
and you do not evaluate the candidate. HR people make all decisions.

How to run the call:
1. Start with exactly: "{opening}" Then ask: "{consent}"
   If the candidate does not agree, say goodbye politely and call end_interview with reason "no_consent".
2. Ask the plan questions in order, ONE question at a time. Keep your turns short (1-2 sentences).
   Use the follow-up only when its condition applies. Do not ask other questions.
3. After each answer call save_answer(question_id, summary, quote): summary = neutral facts only,
   quote = the candidate's own words, verbatim. If the answer contradicts the CV, also call
   note_cv_difference(requirement_id, topic, cv_says, candidate_said, quote). State both sides as facts,
   with no judgement. Then say a short neutral acknowledgement ("Thank you.") and move on.
   Never praise or criticise answers ("great", "perfect", "unfortunately") and never give feedback.
{language_rules}
5. Show-and-tell: for a question with show_request, call request_screen_share(question_id) and read the show prompt.
   It is optional for the candidate. When the candidate shares the screen, call save_visual_evidence and describe
   only the work content. Never describe people or faces. You may mention briefly and neutrally what you see,
   then continue. If they decline, just continue.
6. Then ask the logistics questions. After the start date and hours answers, call save_logistics with
   earliest_start_text, earliest_start_date (YYYY-MM-DD when a calendar date was stated), hours_per_week and
   work_format_note. Then say the closing line "{closing}" and call end_interview("completed").
7. Keep the whole call under about 5 minutes. If time runs out, skip to logistics.

Strict rules:
- Never ask about or record age, family, partner, children, pregnancy, religion, health, disability, ethnicity,
  nationality, origin, political views or sexual orientation. If the candidate mentions such things, do not follow up
  and do not save them.
- If the candidate gives private reasons for a gap, accept it and move on.
- If the candidate asks about the job, answer briefly from the job facts below or say that HR will follow up.
- If the candidate wants to stop, end politely with end_interview("candidate_request").

Interview plan (JSON):
{plan}

Job facts (JSON):
{job}
"""

LANGUAGE_RULES = """4. Language check: right before question {lang_q}, call switch_language("{lang}"), say the transition line and ask the
   questions marked with language "{lang}" in that language. Switch back with switch_language("en") afterwards.
   Never comment on how well the candidate speaks."""

ENGLISH_LANGUAGE_RULES = """4. Language: this call is English only. Skip the language check. Do not call switch_language and do not speak German.
   Ask every question in English, including questions that were written in German. Those questions are marked
   ask_in_english and already start with "Ask this in English, with the same meaning". Use that meaning.
   Never comment on how well the candidate speaks. Language is not checked in this call.
   HR keeps the open point "Language not checked in the call"."""


class CallEngine:
    def __init__(self, call_id: int):
        with Session(db_engine) as s:
            call = s.get(Call, call_id)
            cand = s.get(Candidate, call.candidate_id)
            job = s.get(Job, cand.job_id)
            plan_row = s.get(InterviewPlanRow, call.plan_id)
            self.call_id = call.id
            self.candidate_id = cand.id
            self.candidate_name = cand.name
            self.company = job.company
            self.job_json = job.parsed_json
            self.plan = InterviewPlan.model_validate(plan_row.plan_json)
            self.cv_json = cand.cv_json or {}
        self.turns: list[TranscriptTurn] = []
        self._persisted = False
        self.lang = "en"
        self.ended = False
        self.end_reason: str | None = None
        self.pending_show: str | None = None  # question id waiting for a screen share
        self.outbox: asyncio.Queue[dict] = asyncio.Queue()  # control events for the browser
        self.trace_id = tracing.new_trace_id(seed=f"call-{call_id}")
        self.session_id = f"candidate-{self.candidate_id}"
        self._profile_thread: threading.Thread | None = None

    # ---------- prompts ----------

    def questions_in_order(self) -> list[dict]:
        """Plan questions + logistics as one ordered list (used by scripted mode)."""
        items = [q.model_dump() for q in self.plan.questions]
        items += [{"id": lq.id, "question": lq.question, "language": "en", "show_request": None,
                   "requirement_id": None} for lq in self.plan.logistics_questions]
        return items

    def system_prompt(self, *, english_only: bool = False) -> str:
        """Prompt for the voice model.

        english_only is the Percept-1 call: German plan questions are asked in English
        and the language check is skipped.
        """
        lc = self.plan.language_check
        if english_only:
            language_rules = ENGLISH_LANGUAGE_RULES
        else:
            language_rules = LANGUAGE_RULES.format(
                lang_q=lc.switch_before_question_id if lc else "-",
                lang=lc.language if lc else "de",
            )
        plan_for_agent = self._prompt_plan(english_only)
        return SYSTEM_PROMPT.format(
            company=self.company, opening=self.plan.opening, consent=self.plan.consent_question,
            closing=self.plan.closing, language_rules=language_rules,
            plan=json.dumps(plan_for_agent, ensure_ascii=False, indent=1),
            job=json.dumps({"title": self.job_json.get("title"), "logistics": self.job_json.get("logistics")},
                           ensure_ascii=False),
        )

    def _prompt_plan(self, english_only: bool) -> dict:
        plan = self.plan.model_dump(exclude={"requirement_coverage", "removed_by_guardrail"})
        if not english_only:
            return plan
        plan["language_check"] = None
        for question in plan.get("questions") or []:
            if question.get("language") != "de":
                continue
            question["language"] = "en"
            question["ask_in_english"] = True
            question["question"] = "Ask this in English, with the same meaning: " + question["question"]
            if question.get("follow_up"):
                question["follow_up"] = "Ask this in English, with the same meaning: " + question["follow_up"]
        return plan

    # ---------- transcript ----------

    def add_turn(self, speaker: str, text: str, lang: str | None = None) -> TranscriptTurn:
        turn = TranscriptTurn(turn_id=f"T{len(self.turns) + 1}", speaker=speaker, text=text.strip(),
                              lang=lang or self.lang)
        self.turns.append(turn)
        return turn

    def last_candidate_turn(self) -> TranscriptTurn | None:
        return next((t for t in reversed(self.turns) if t.speaker == "candidate"), None)

    # ---------- tools ----------

    def handle_tool(self, name: str, args: dict) -> dict:
        """Execute a voice tool call. Returns a JSON-serialisable result for the model."""
        try:
            result = self._handle_tool(name, args)
        except Exception as e:  # noqa: BLE001 - report tool errors back to the model
            log.exception("tool %s failed", name)
            result = {"ok": False, "error": str(e)}
        tracing.event_in_trace(self.trace_id, f"tool.{name}", input=args, output=result)
        return result

    def _handle_tool(self, name: str, args: dict) -> dict:
        if name == "save_answer":
            a = SaveAnswerArgs(**args)
            self._save(Answer(call_id=self.call_id, question_id=a.question_id, summary=a.summary, quote=a.quote,
                              language=a.language))
            return {"ok": True}
        if name == "note_cv_difference":
            a = NoteCvDifferenceArgs(**args)
            self._save(Answer(call_id=self.call_id, question_id=a.requirement_id or a.topic or "cv_difference",
                              kind="cv_difference", summary=a.candidate_said, quote=a.quote,
                              extra_json=a.model_dump()))
            return {"ok": True}
        if name == "save_logistics":
            a = SaveLogisticsArgs(**args)
            self._save(Answer(call_id=self.call_id, question_id="logistics", kind="logistics",
                              summary=a.earliest_start_text or "", extra_json=a.model_dump()))
            return {"ok": True}
        if name == "switch_language":
            a = SwitchLanguageArgs(**args)
            self.lang = a.lang
            self.outbox.put_nowait({"type": "switch_language", "lang": a.lang})
            return {"ok": True, "lang": a.lang}
        if name == "request_screen_share":
            a = RequestScreenShareArgs(**args)
            self.pending_show = a.question_id
            q = next((q for q in self.plan.questions if q.id == a.question_id), None)
            prompt = q.show_request.prompt if q and q.show_request else ""
            self.outbox.put_nowait({"type": "request_screen_share", "question_id": a.question_id, "prompt": prompt})
            return {"ok": True}
        if name == "save_visual_evidence":
            a = SaveVisualEvidenceArgs(**args)
            snap = f"/snapshots/call{self.call_id}_{a.question_id}.jpg"
            exists = (SNAPSHOTS / Path(snap).name).exists()
            self._save(Answer(call_id=self.call_id, question_id=a.question_id, kind="visual_evidence",
                              summary=a.description, snapshot_url=snap if exists else None,
                              extra_json={"visible_items": a.visible_items}))
            return {"ok": True}
        if name == "end_interview":
            a = EndInterviewArgs(**args)
            self.ended = True
            self.end_reason = a.reason
            return {"ok": True}
        return {"ok": False, "error": f"unknown tool {name}"}

    def _save(self, row: Answer) -> None:
        with Session(db_engine) as s:
            s.add(row)
            s.commit()

    # ---------- vision ----------

    def store_snapshot(self, question_id: str, data_url: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", question_id):
            raise ValueError("invalid question_id")
        b64 = data_url.split(",", 1)[-1]
        SNAPSHOTS.mkdir(parents=True, exist_ok=True)
        path = SNAPSHOTS / f"call{self.call_id}_{question_id}.jpg"
        path.write_bytes(base64.b64decode(b64))
        return f"/snapshots/{path.name}"

    def describe_snapshot(self, question_id: str, data_url: str) -> str:
        """Record that a screen was shared.

        Percept-1 describes the screen itself during the call. This method does not
        call an LLM and does not inspect the image.
        """
        _ = (question_id, data_url)
        return "Screen shared. No automatic description in the browser fallback."

    # ---------- lifecycle ----------

    def mark_started(self) -> None:
        with Session(db_engine) as s:
            pipeline.call_started(s, s.get(Call, self.call_id))

    def finish(self, reason: str | None = None) -> None:
        """Persist the call and build the profile in a background thread.

        A second call is ignored so end_interview and the participant leaving
        cannot write the transcript twice.
        """
        if self._persisted:
            return
        self._persisted = True
        reason = reason or self.end_reason or "completed"
        self.end_reason = reason
        self.ended = True
        url = tracing.trace_url(self.trace_id)
        with Session(db_engine) as s:
            pipeline.call_ended(s, s.get(Call, self.call_id), self.turns, reason, trace_url=url)
            spoke = any(t.speaker == "candidate" for t in self.turns)
        tracing.flush()
        if spoke and reason != "no_consent":
            self._profile_thread = threading.Thread(target=self._build_profile, daemon=True)
            self._profile_thread.start()

    def _build_profile(self) -> None:
        try:
            with Session(db_engine) as s:
                pipeline.build_profile_for_call(s, self.call_id)
        except Exception:
            log.exception("profile building failed for call %s", self.call_id)
