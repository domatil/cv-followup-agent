# Coordination plan: CV Follow-Up Agent without an LLM API

Coordinator: Claude (plans, reviews, decides the next task).
Builder: Grok Build (Grok Premium subscription, implements the task cards below).
Team: 3 people. Build window: until 18:00.

## 1. Constraints and what we use

- **No LLM API** (no xAI key, no other LLM key). The app never calls an LLM API.
- **Grok Premium / Grok Build** is our LLM at build time: it reads job postings and CVs and writes the
  analysis as JSON files. After a call it can enrich the HR profile.
- **Mazed Percept-1** (hackathon key, $50 credit) runs the live call: audio only (it hears and speaks).
  It runs only inside a **LiveKit** room (free LiveKit Cloud account). English only during the beta.
- **Langfuse** (free cloud account): traces tool calls, guardrail hits and the pipeline. No LLM needed.
- **Browser fallback**: our existing call page with Chrome speech (free, built in). Works today, also in German.
- **No screen sharing, no camera, no screenshots** (team decision, data protection): the call is audio only.
- Optional: **Olostep** (hackathon credits) to read a job posting from a URL.

## 2. Architecture

```
BEFORE THE CALL (Grok Build = LLM)      DURING THE CALL                         AFTER THE CALL
----------------------------------      ----------------------------------      ------------------------------
job posting + CV PDFs                   A) Mazed Percept-1 in a LiveKit room    1) Instant: profile built by
python -m tools.agent_task ... prints      (English, audio only)                  rules from the tool calls
prompt + input + JSON schema               tools run in OUR Python process:         (no LLM)
Grok Build writes fixtures/*.json          save_answer, note_cv_difference,     2) Optional: Grok Build
python -m tools.validate                   note_cv_difference, save_logistics,     enriches the profile from
(schemas + guardrails)                     end_interview -> CallEngine (exists)    the transcript, HR reloads
python -m seed.seed                     B) Fallback: browser call page with
                                           Chrome speech + scripted interviewer
                                           (works today, EN + DE)
Langfuse: one trace per candidate session (pipeline, tool calls, guardrail hits)
```

What stays as it is: schemas, DB, pipeline, status machine, guardrails, `CallEngine` (voice/session.py),
browser call page, Streamlit pages, seed data, tests. `LLM_MODE=mock` already loads JSON from `fixtures/`;
we rename it to **precomputed** and remove the live LLM path.

## 3. Rules for Grok Build (paste once at the start of every session)

```
You are working on the repo "cv-followup-agent" (Python 3.11+, FastAPI, SQLModel, Streamlit).
Hard rules:
- No LLM API calls in the app (no OpenAI/xAI/Gemini client calls). Allowed external services:
  Mazed Percept-1 via LiveKit, LiveKit Cloud, Langfuse, Olostep. Keys only in .env (gitignored).
- The product never scores, ranks, rates, filters or rejects candidates. No "fit", "score",
  "rating", "recommendation" anywhere in code, prompts or UI. Facts only.
- Never analyse tone, emotion or confidence. Content of answers only.
- Never ask about or store age, family, children, pregnancy, religion, health, ethnicity, origin.
- Keep the schemas in backend/app/schemas/ as the contract. Extend, don't break.
- After every task run: .venv/bin/python -m pytest -q tests   (all tests must pass)
- One commit per task, message "T<n>: <what>". Do not use em dashes in any text you write.
- Work on branch main. Do not create or switch branches. Never open or print .env.
- Definition of Done (every task that touches data, API or UI):
  1. A test checks real content through the same API the UI uses (/terminal/...), not only status
     codes: no page or panel may be empty for a stage where data exists. tests/test_demo_data.py
     (out["empty"]) is the pattern; extend it when you add a field or a page.
  2. python -m seed.seed --reset, then open http://localhost:4317 and look at the changed page for
     at least one candidate in each affected stage (NEW, PLANNED, CALL_READY, PROFILE_READY, decided).
  3. cd web && npx tsc --noEmit -p . and npx eslint on the changed files pass.
  4. python -m tools.validate passes. Report what you checked in your final message.
```

## 4. Task cards (copy one card at a time into Grok Build)

### T1: Precomputed mode, Grok Build as the LLM (P1, ~45 min)

```
Goal: "precomputed" is the only LLM mode; Grok Build produces the JSON.
1. backend/app/config.py: LLM_MODE default "precomputed"; treat "mock" as "precomputed". Add
   property is_precomputed (keep is_mock as an alias). Remove LLM_API_KEY/LLM_BASE_URL/LLM_MODEL
   usage and the live branch in agents/llm.py (structured() just returns the precomputed object).
   Remove describe_snapshot's LLM call in voice/session.py (Percept-1 describes the screen itself).
2. tools/agent_task.py:
     python -m tools.agent_task job seed/job_posting.md
     python -m tools.agent_task cv seed/cvs/<name>.pdf
     python -m tools.agent_task plan <candidate_slug>
   Each prints ONE self-contained task for a coding agent: the system prompt from
   backend/app/agents/prompts/<agent>.md, the input (job text / CV text via services/pdf.py /
   job JSON + CV JSON), the JSON schema (model_json_schema() of JobParsed / CVExtraction /
   PlannerOutput) and the exact output path (fixtures/job_parsed.json, fixtures/cv/<slug>.json,
   fixtures/plan/<slug>.json). slug = agents.fixtures.slugify(full name).
3. tools/validate.py: validate every fixture against its schema; run
   guardrails.protected_topic_hits on every question; check sum(max_seconds) <= 300 and at most
   one show_request per plan. Clear report, exit code 1 on any error.
4. Unknown CV upload: today cv_parser falls back to another candidate's fixture. Instead keep the
   candidate in status NEW, save the PDF, return the hint
   "Needs preprocessing: python -m tools.agent_task cv <path>". Add POST /candidates/{id}/reload
   (re-read fixtures, create the plan, NEW -> PLANNED) in a new file backend/app/api/admin.py
   (APIRouter, included in main.py with one line).
Acceptance: tools.validate passes; pytest passes; an unknown PDF gives a NEW candidate with the hint.
```

### T2: Profile built by rules, no LLM (P1, ~45 min)

```
Goal: build the EnrichedProfile from plan + tool-call rows + transcript, without any LLM.
File: backend/app/agents/profile_builder.py, new function build_profile_rules(...) with the same
signature as build_profile; build_profile uses it (stop using fixtures/profile).
Rules:
- For each job requirement: plan questions with that requirement_id. Answer rows give facts
  (= summary) and quotes (Quote(text=answer.quote, turn_id=<candidate turn containing it>)).
- status: a "cv_difference" row for the requirement, or an answered question with source
  "inconsistency" -> "differs_from_cv"; answered + plan cv_status "confirmed" -> "confirmed";
  answered + "unclear"/"missing" -> "clarified"; not answered -> "not_discussed".
  cv_note = coverage cv_evidence or note.
- gaps_clarified / vague_claims_clarified: answers to questions with source gap / vague_claim.
- differences_from_cv: from "cv_difference" rows (written by Percept-1, see T3); if there are
  none for an answered inconsistency question, use cv_says = the CV inconsistency description,
  candidate_said = the answer summary. Neutral wording.
- logistics: from "logistics" rows (T3); otherwise from the answers to logistics questions with a
  simple date parser (month names EN + DE, "first of February", "in one month", "sofort").
- languages_used_in_call / language_segment from the transcript turn languages.
- open_points: must requirements not discussed and
  unanswered plan questions.
Keep guardrails.verify_quotes and evaluative_language as they are.
Test: replay fixtures/transcript/sofia_marin.json through the scripted interviewer (see
tests/test_e2e.py): R6 "clarified", G1 in gaps_clarified, a difference for I1,
earliest_start_date "2027-02-01" for call date 2026-12-18, no evaluative words.
```

### T3: New call tools for Percept-1 (P2, ~30 min, before T4)

```
Goal: Percept-1 hands us structured facts during the call, so no LLM is needed afterwards.
1. backend/app/schemas/voice.py: add
   NoteCvDifferenceArgs(requirement_id: str | None, topic, cv_says, candidate_said, quote)
   SaveLogisticsArgs(earliest_start_text: str | None, earliest_start_date: str | None (YYYY-MM-DD),
                     hours_per_week: float | None, work_format_note: str | None)
   and add both to VOICE_TOOLS with neutral descriptions.
2. backend/app/voice/session.py: handle both in _handle_tool; store as Answer rows with kind
   "cv_difference" / "logistics" and the args in extra_json.
3. SYSTEM_PROMPT: after an answer that contradicts the CV call note_cv_difference (neutral, no
   judgement); after the start date / hours answers call save_logistics.
4. ScriptedInterviewer (fallback): call save_logistics after L1 with the answer text.
Acceptance: pytest passes; a new test calls both tools through CallEngine.handle_tool.
```

### T4: Percept-1 call via LiveKit (P2, ~2 h, the main build)

```
Goal: the candidate call runs with Mazed Percept-1 in a LiveKit room. Docs: https://percept.mazed.ai
Setup: pip install "livekit-agents~=1.8" livekit-api python-dotenv
       pip install "livekit-plugins-mazed @ https://percept.mazed.ai/downloads/livekit_plugins_mazed-0.1.0-py3-none-any.whl"
       .env: MAZED_API_KEY, LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET (LiveKit Cloud project)
First test Percept-1 alone with the quickstart from the docs and the LiveKit Agents Playground.
1. backend/app/voice/livekit_agent.py: LiveKit Agents worker (agent_name "cv-followup").
   Room name == call token -> look up the Call -> CallEngine(call_id).
   AgentSession(llm=mazed.realtime.RealtimeModel(voice="sophie", keyterms=[company, candidate
   name, tools from the CV])). Agent(instructions=engine.system_prompt() adapted to English only,
   tools=[@function_tool wrappers that call engine.handle_tool(...)]).
   Greeting: session.generate_reply(instructions="Say the opening line and ask for consent").
   Transcripts: subscribe to the AgentSession conversation/transcription events and call
   engine.add_turn("agent"|"candidate", text, "en"). On end_interview or when the participant
   leaves: engine.finish(reason). Run: python -m backend.app.voice.livekit_agent dev
2. FastAPI (new file backend/app/api/livekit.py, included in main.py with one line):
   GET /call/{token}/livekit -> {url, token} via livekit.api.AccessToken (identity
   "candidate-<id>", room = call token, may publish the microphone only) with agent dispatch for
   "cv-followup" (check the LiveKit docs for token-based agent dispatch).
3. Call page: if /call/{token}/info returns provider "mazed", use livekit-client from a CDN:
   connect, publish the mic, play agent audio, show transcripts. No screen share, no camera.
4. Percept-1 is English only: in mazed mode skip the plan's language_check, ask German questions
   in English and add the open point "Language not checked in the call".
5. VOICE_PROVIDER=mazed uses this; VOICE_PROVIDER=text keeps the browser fallback.
Acceptance: one real call with a teammate as the candidate: transcript stored, answers saved, status PROFILE_READY.
```

### T5: Better browser fallback (P1 after T2, ~1 h)

```
Goal: the fallback call (VOICE_PROVIDER=text, ScriptedInterviewer) feels natural, EN + DE.
- Follow-up by rule: if a question has follow_up and the answer has fewer than 12 words, ask it
  once, then save both answers together.
- "Can you repeat?" / "Wie bitte?" -> repeat the last question, nothing saved.
- Consent: yes/ja/okay/sure/klar/gerne -> continue; no/nein -> end politely (no_consent).
- Neutral rotating acknowledgements, never praise or judge.
- Call page: "Question 3 of 8", 5 minute timer, German voice (de-AT/de-DE) for German questions.
Acceptance: a full fallback call in Chrome with a real microphone; tests extended.
```

### T6: Grok Build enriches the profile after the call (P1, optional, ~45 min)

```
1. python -m tools.agent_task profile <call_id> prints the profile_builder.md prompt, job/CV/plan
   JSON, saved tool-call rows, the transcript with turn ids, the EnrichedProfile schema and the
   output path fixtures/profile_call/<call_id>.json.
2. POST /calls/{call_id}/reload_profile (api/admin.py): load the file, run verify_quotes +
   evaluative_language, store a new EnrichedProfileRow with source "grok_build" (rules: "rules").
3. tools/validate.py also validates fixtures/profile_call/*.json.
```

### T7: UI (P3, ~1 h)

```
- Sidebar: "Analysis: precomputed by Grok Build · Call: Percept-1 (Mazed) | browser fallback".
- Plans page: NEW candidates show the preprocessing command and a "Reload" button.
- Candidate page: differences (cv_difference rows), logistics, badge
  "Profile: rules" or "Profile: enriched by Grok Build", "Reload profile" button, Langfuse links.
- Dashboard filters stay fact-based (start date, German in call, differs from CV).
Never add a score, ranking or recommendation.
```

### T8: Langfuse (P3, ~30 min)

```
Free Langfuse Cloud project; LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY / LANGFUSE_HOST in .env.
Without LLM calls, trace explicitly with agents/tracing.py: one trace per call (voice_call span,
tool.* events, guardrail.* events) and spans for seed/reload/profile building, all with session
"candidate-<id>". Check the trace URL appears on the candidate page.
```

### T9: Olostep job URL (optional, only if time is left)

```
services/web.py: if OLOSTEP_API_KEY is set, fetch the job URL as markdown via Olostep (check their
docs), else keep the plain HTTP fetch. The fetched text then still goes through Grok Build (T1).
```

### T10: Demo hardening (everyone, until the 18:00 freeze)

```
- All fixtures generated by Grok Build and validated, python -m seed.seed --reset.
- Agent worker, API and Streamlit running; LiveKit and Mazed tested 30 minutes before the demo.
- Fallback ready: switch VOICE_PROVIDER=text if Percept-1 fails (also shows German).
- Rehearse 3 times, record a backup video of a full call.
```

### T12: Remove screen sharing completely, audio only (P1, ~40 min, before T5)

```
Goal: the call is audio only. No screen share, no camera, no screenshots, no visual evidence,
anywhere (team decision, data protection). Remove the feature, do not just hide it.
1. Plan: remove ShowRequest and the show_request field from backend/app/schemas/plan.py. Remove
   show_request from all fixtures/plan/*.json. planner.md prompt: no show-and-tell, the call
   is audio only. tools/agent_task.py and tools/validate.py: drop show_request; validate fails
   if any plan JSON still contains "show_request".
2. Call tools: remove request_screen_share and save_visual_evidence from schemas/voice.py
   (VOICE_TOOLS and the args models), voice/session.py (_handle_tool, SYSTEM_PROMPT, any
   [SCREEN] handling), voice/text_provider.py (ScriptedInterviewer), voice/base.py,
   voice/livekit_agent.py (function_tool wrappers, data-channel forwarding) and
   voice/grok_realtime.py. SYSTEM_PROMPT: never ask the candidate to show anything.
3. LiveKit: api/livekit.py token may publish ONLY the microphone (can_publish_sources=
   ["microphone"]). Remove POST /call/{token}/snapshot and the screenshot code. In
   livekit_agent.py the agent must not receive any video: audio-only room input (check the
   LiveKit Agents docs, e.g. video input disabled) and no video in the RealtimeModel.
4. Storage: remove data/snapshots usage and the /snapshots static mount in main.py / db.py.
   Answer rows of kind "visual_evidence" are no longer written. Profile: remove visual_evidence
   from schemas/profile.py, profile_builder.py, prompts/profile_builder.md and
   fixtures/profile/sofia_marin.json. Remove any [SCREEN] turns from fixtures/transcript.
5. Call page (static/call/index.html, call.js, call.css): remove the "Share my screen"
   button, getDisplayMedia, setScreenShareEnabled, frame capture and upload. Only the mic.
6. Streamlit: remove show-and-tell from frontend/Plans.py and screenshot / visual evidence
   from frontend/pages/2_Candidate.py.
7. Tests: remove screen tests; add tests that (a) VOICE_TOOLS has no screen/visual tool,
   (b) the LiveKit token grants only the microphone source, (c) no plan fixture has
   show_request, (d) /call/{token}/snapshot returns 404.
Acceptance: grep -rniE "screen_share|getDisplayMedia|show_request|visual_evidence|snapshot"
backend frontend fixtures tools tests  -> only the new negative tests match;
pytest passes; python -m tools.validate passes; python -m seed.seed --reset works.
```

## 5. Who does what

| Person | Grok Build tasks | Own tasks |
|---|---|---|
| P1 | T1, T2, T5, T6 | With Grok Build: precompute job + 3 CVs + plans, run tools.validate |
| P2 | T3, T4 | LiveKit Cloud project, test Percept-1 in the Agents Playground first |
| P3 | T7, T8, T9 | Langfuse account, demo script, pitch, backup video |

## 6. Timeline

| Time | Milestone |
|---|---|
| +0:30 | Code on every laptop, pytest green, LiveKit + Langfuse accounts, Percept-1 quickstart works |
| +1:30 | T1 + T3 done, fixtures for job + 3 CVs + plans generated by Grok Build and valid |
| +2:30 | T2 done: profile by rules after a fallback call |
| +3:30 | T4: first real Percept-1 call end to end |
| +4:30 | T5, T7, T8 done, full demo run |
| 18:00 | Code freeze and submission (rehearsal and backup video before) |

**Cut order if late:** T9, T6, T5. If T4 does not work by 16:30, the demo
runs on the browser fallback, which already works end to end today.

## 7. Demo story

1. Plans page: the job and 3 CVs with personalized questions, "prepared by Grok Build".
2. Dashboard: create the call link for Sofia Marin, open it in Chrome.
3. A judge plays Sofia with Percept-1: gap in 2024, "4 years" vs the dates, a concrete Python analysis
   described in words, start date. Audio only, no screen sharing (data protection).
4. Candidate page: profile appears right after the call with the judge's own quotes, the
   difference to the CV and the Langfuse trace of every tool call.
5. Optional: short fallback call in German to show the language check.

## 8. Coordination loop with Claude

After each task, paste into the Claude chat: the task id, `git log --oneline -3` (if you use git locally),
the pytest summary line and anything that failed. Claude answers with fixes or the next card.
