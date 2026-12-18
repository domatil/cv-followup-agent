# CV Follow-Up Agent

AI voice agent that replaces the first-round HR phone screen. It reads the job posting and the CV, finds what is
unclear or missing, calls the candidate (browser call link) and asks targeted follow-up questions. Output: an enriched,
fact-only candidate profile for HR.

**Core principle:** the agent never scores, ranks, filters or rejects. It only collects and clarifies facts.
No tone/emotion analysis. Every decision is a manual HR action.

## Run

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                       # LLM_MODE=mock works without any key
python -m seed.seed --reset                # demo job + 3 CVs, parsed and planned
uvicorn backend.app.main:app --port 8000
cd frontend && streamlit run Plans.py      # second terminal
python -m pytest -q tests                  # mock-mode tests, incl. a full websocket call
```

- `LLM_MODE=mock`: agents return hand-written fixtures from `fixtures/`, the call uses a scripted interviewer.
- `LLM_MODE=live` + `LLM_API_KEY`: Grok (or any OpenAI-compatible API via `LLM_BASE_URL`) for parsing, planning, the interviewer (function calling), vision and profile.
- `VOICE_PROVIDER=text`: browser speech-to-text/text-to-speech (Chrome/Edge) or typing. `grok` / `mazed`: TODO.
- Langfuse: set `LANGFUSE_*` and every LLM call, tool call and guardrail hit is traced (session = candidate).

See `GROK_BUILD_PLAN.md` (coordination, no API key mode) and `TEAM_BRIEFING_DE.md` (team briefing in German).

## Flow

`NEW -> PLANNED -> CALL_SENT -> IN_CALL -> COMPLETED -> PROFILE_READY -> HR_DECIDED` (NO_ANSWER -> retry, max 2)

1. `agents/job_parser.py`: job text/URL -> `schemas/job.py`
2. `agents/cv_parser.py`: PDF text -> `schemas/cv.py` (gaps computed in `services/dates.py`; protected data dropped)
3. `agents/planner.py`: -> `schemas/plan.py` (guardrail drops protected-topic questions, no screen sharing)
4. `voice/session.py`: CallEngine with system prompt, tools, transcript; providers in `voice/`
5. `agents/profile_builder.py`: -> `schemas/profile.py` (quotes verified against the transcript)
6. `frontend/`: Plans, Dashboard (fact filters), Candidate (CV vs clarified, quotes linked to transcript)

## Demo

1. Plans page: job + 3 CVs, personalized questions per candidate.
2. Dashboard: "Create call link" for Sofia Marin, open it in Chrome.
3. Judge answers: gap 2024, "4 years" vs dates, Python project (described in words, audio only), switch to German, start date.
4. Candidate page: differences to CV, gap explanation, quotes linked to the transcript, Langfuse trace.
