# CV Follow-Up Agent

AI voice agent that replaces the first-round HR phone screen. It reads the job posting and the CV, finds what is
unclear or missing, calls the candidate (browser call link) and asks targeted follow-up questions. Output: an enriched,
fact-only candidate profile for HR.

**Core principle:** the agent never scores, ranks, filters or rejects. It only collects and clarifies facts.
No tone/emotion analysis. Every decision is a manual HR action.

## Run

Setup once, from the repo root:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cd web && npm install && cd ..
cp .env.example .env
cp web/.env.example web/.env.local
python -m seed.seed --reset
```

In `.env`, call links use the Terminal:

```bash
PUBLIC_BASE_URL=http://localhost:4317
```

Start API, the LiveKit worker when `VOICE_PROVIDER=mazed`, and the Terminal:

```bash
scripts/dev.sh
```

Open http://localhost:4317. That is the only address. Next proxies FastAPI, which listens on 127.0.0.1:8000. Ctrl+C stops the stack. `scripts/stop.sh` stops the same processes by port.

`VOICE_PROVIDER=text` uses the browser call page (speech or typing). `VOICE_PROVIDER=mazed` uses Percept-1 through LiveKit. The call page still loads from http://localhost:4317/call/<token>.

```bash
.venv/bin/python -m pytest -q tests
```

### Streamlit backup

The Streamlit UI talks to FastAPI directly. It is not the address to open for the Terminal.

```bash
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
cd frontend && ../.venv/bin/streamlit run Plans.py --server.address 127.0.0.1
```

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
