**English** | [Deutsch](README.de.md)

# CV Follow-Up Agent

A voice agent that takes over the first HR phone screen. It reads the job posting and the CV, finds what is unclear or missing, and calls the candidate through a browser call link. In that call it asks only the follow-up questions that matter for this job. HR gets back a candidate profile that holds facts only.

## What it does

1. Reads the job posting and the CV.
2. Plans targeted follow-up questions: unclear dates, vague skills, missing logistics such as start date.
3. Calls the candidate through a browser link.
4. Builds an enriched profile. Every quote in it is checked against the transcript.

HR then invites, pools or rejects. That step is always manual.

## Hard rules

The agent collects and clarifies facts. That is all it does.

| Allowed | Not allowed |
|---|---|
| Collect and clarify facts | Score, rank, filter or reject |
| Quote the transcript | Analyse tone, voice or emotion |
| Show differences between CV and clarified facts | Invite or reject automatically |
| Drop protected topics | Ask about age, family, children, religion, health, ethnicity or origin |

Every hiring decision stays with a human.

## Contents

1. [Quick start](#quick-start)
2. [Configuration](#configuration)
3. [Tests](#tests)
4. [Streamlit backup UI](#streamlit-backup-ui)
5. [How it works](#how-it-works)
6. [Demo in five steps](#demo-in-five-steps)
7. [Further documents](#further-documents)
8. [Team](#team)

## Quick start

You need Python 3 and Node.js with npm. Run every command from the repository root.

**1. Set up once**

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cd web && npm install && cd ..
cp .env.example .env
cp web/.env.example web/.env.local
python -m seed.seed --reset
```

The last command fills the database with demo data: 3 jobs and 39 fictional candidates.

**2. Start**

```bash
scripts/dev.sh
```

This starts the API, the Terminal (web interface) and, if `VOICE_PROVIDER=mazed` is set, the LiveKit worker.

**3. Open**

Open http://localhost:4317. That is the only address you need. The Terminal forwards API requests to FastAPI, which listens on `127.0.0.1:8000`.

**4. Stop**

Press Ctrl+C in the same terminal. If processes are still running, `scripts/stop.sh` stops them by port.

## Configuration

Both settings live in `.env`.

| Variable | Value | Meaning |
|---|---|---|
| `PUBLIC_BASE_URL` | `http://localhost:4317` | Base address for call links. Must point to the Terminal, not to the API. |
| `VOICE_PROVIDER` | `text` | Call in the browser by speech or typing. No voice service needed. |
| `VOICE_PROVIDER` | `mazed` | Call through Percept-1 via LiveKit. `scripts/dev.sh` then also starts the LiveKit worker. |

With either provider, the call page loads from `http://localhost:4317/call/<token>`.

## Tests

```bash
.venv/bin/python -m pytest -q tests
```

## Streamlit backup UI

<details>
<summary>Show commands</summary>

A second interface for when the Terminal is not available. It talks to FastAPI directly and is not a replacement for the address above.

```bash
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
cd frontend && ../.venv/bin/streamlit run Plans.py --server.address 127.0.0.1
```

</details>

## How it works

### Status of an application

```text
NEW -> PLANNED -> CALL_SENT -> IN_CALL -> COMPLETED -> PROFILE_READY -> HR_DECIDED
```

If the candidate does not answer, the status becomes `NO_ANSWER` and the call is retried, at most 2 times.

### Steps and files

| Step | File | Result | Detail |
|---|---|---|---|
| 1. Read the job | `agents/job_parser.py` | `schemas/job.py` | Accepts job text or a URL. |
| 2. Read the CV | `agents/cv_parser.py` | `schemas/cv.py` | Reads PDF text. Gaps in the CV are computed in `services/dates.py`. Protected data is dropped. |
| 3. Plan questions | `agents/planner.py` | `schemas/plan.py` | A guardrail removes questions on protected topics. No screen sharing. |
| 4. Hold the call | `voice/session.py` | Transcript | `CallEngine` with system prompt and tools. Voice providers live in `voice/`. |
| 5. Build the profile | `agents/profile_builder.py` | `schemas/profile.py` | Every quote is checked against the transcript. |
| 6. Show it to HR | `frontend/` | Interface | Pages: Plans, Dashboard (fact filters), Candidate (CV next to clarified facts, quotes linked to the transcript). |

## Demo in five steps

1. **Start:** run `.venv/bin/python -m seed.seed --reset`, then `scripts/dev.sh`, and open http://localhost:4317.
2. **Look at the pipeline:** 3 jobs, 39 fictional candidates in every stage. Open Sofia Marin. The CV analysis shows three open points: a gap in 2024, "4 years" of experience that do not match the dates, and vague skill entries. Below are the planned questions.
3. **Create the call:** click "Anruf-Link". The app creates the call and a prepared email to the candidate. Open the link in Chrome.
4. **Hold the call:** a judge answers as Sofia, by voice only. Topics: the gap, the 4 years, a Python analysis described in words, the possible start date.
5. **Check the result:** the candidate page shows the fact-only profile. Each quote links to its place in the transcript, and differences to the CV are marked. HR confirms the open points and decides: invite, pool or reject. There is no score anywhere.

## Further documents

| File | Content |
|---|---|
| [AGENTS.md](AGENTS.md) | For coding agents: setup, hard rules, running and checking everything, Definition of Done. |
| [GROK_BUILD_PLAN.md](GROK_BUILD_PLAN.md) | Coordination and the mode without an API key. |
| [TEAM_BRIEFING_DE.md](TEAM_BRIEFING_DE.md) | Team briefing in German. |

## Team

Built at the Grok Build Hackathon Vienna (WU Wien) on 18 December 2026.

| Contributor | GitHub |
|---|---|
| Dominik Kravecas | [@domatil](https://github.com/domatil) |
| bubbleboybtw | [@bubbleboybtw](https://github.com/bubbleboybtw) |
| WallstreetLeo | [@WallstreetLeo](https://github.com/WallstreetLeo) |
