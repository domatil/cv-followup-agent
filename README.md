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

## See it

![Demo: pipeline, CV analysis, a call in the browser and the fact profile for HR](docs/demo/demo.gif)

Full video: [docs/demo/demo.mp4](docs/demo/demo.mp4) (75 seconds, sped up, no sound). The call in the video is typed in the browser fallback; with Percept-1 the same plan runs as a voice call.

| Start | Pipeline |
|---|---|
| ![Start page with counts per stage and the personal queue](docs/screenshots/01-start.png) | ![Pipeline with 39 demo applications and the side panel](docs/screenshots/02-pipeline.png) |
| **Before the call:** CV analysis and call plan | **After the call:** profile for HR with quotes |
| ![CV analysis of Marek Novak with gaps, vague claims and prepared questions](docs/screenshots/03-cv-analysis.png) | ![Profile of Sarah Lechner with open points and quotes linked to transcript turns](docs/screenshots/04-hr-profile.png) |

## Contents

1. [See it](#see-it)
2. [Quick start](#quick-start)
3. [Configuration](#configuration)
4. [Tests](#tests)
5. [Streamlit backup UI](#streamlit-backup-ui)
6. [How it works](#how-it-works)
7. [Demo in five steps](#demo-in-five-steps)
8. [Further documents](#further-documents)
9. [Team](#team)

## Quick start

You need Python 3.12 and Node.js 20.9 or newer with npm. Run every command from the repository root.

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

All settings live in `.env`. Keys go only into `.env`: a person enters them, and they are never committed.

| Variable | Value | Meaning |
|---|---|---|
| `PUBLIC_BASE_URL` | `http://localhost:4317` | Base address for call links. Must point to the Terminal, not to the API. |
| `VOICE_PROVIDER` | `text` | Call in the browser by speech or typing. No voice service needed. |
| `VOICE_PROVIDER` | `mazed` | Call through Percept-1 via LiveKit. `scripts/dev.sh` then also starts the LiveKit worker. |

| `MAZED_API_KEY` | key | Needed only for `VOICE_PROVIDER=mazed`, the live Percept-1 call. |
| `LIVEKIT_URL` | URL | Needed only for `VOICE_PROVIDER=mazed`. |
| `LIVEKIT_API_KEY` | key | Needed only for `VOICE_PROVIDER=mazed`. |
| `LIVEKIT_API_SECRET` | secret | Needed only for `VOICE_PROVIDER=mazed`. |
| `ANALYSIS_API_KEY` | key | Optional. AI analysis of CVs and question plans. Empty means rule-based analysis. |
| `ANALYSIS_BASE_URL` | URL | Optional. OpenAI-compatible endpoint for the AI analysis. |
| `ANALYSIS_MODEL` | model name | Optional. Model used for the AI analysis. |

With either provider, the call page loads from `http://localhost:4317/call/<token>`.

## AI analysis: API or coding agent

Order for every application: the precomputed Grok Build fixture (only the exact demo documents), then the AI API if a key is set, then rules.

**Option A: API.** Put an OpenAI-compatible key into `.env`, for example:

```
ANALYSIS_API_KEY=...
ANALYSIS_BASE_URL=https://api.x.ai/v1
ANALYSIS_MODEL=grok-4
```

Restart `scripts/dev.sh`. API errors fall back to rules, guardrails run on every result, and the candidate page shows "KI-Agent (API)". Note: the CV text is then sent to that provider.

**Option B: coding agent (Claude Code, Grok Build).** No key in the app. Open the repository and ask the agent to "Follow AGENTS.md section 10b B". It writes the analysis files with `python -m tools.agent_task`, checks them with `python -m tools.validate` and reloads the candidate.

**Both at once.** Agent files win over the API, and the API wins over rules. The agent only redoes candidates that were analysed by rules or not at all, so it never overwrites an API result.

## Tests

```bash
.venv/bin/python -m pytest -q tests
.venv/bin/python -m tools.validate
```

`tools.validate` must end with "OK".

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

### Architecture

The browser only talks to the Next.js Terminal on port 4317, which proxies to FastAPI on 127.0.0.1:8000. More detail and the status diagram: [docs/architecture.md](docs/architecture.md).

```mermaid
flowchart TB
  HR["HR browser"] --> UI["Next.js Terminal, web/, port 4317, proxy"]
  UI --> API["FastAPI, backend/, 127.0.0.1:8000"]
  API --> DB[("SQLite, data/app.db")]

  subgraph BRAIN["Inside FastAPI"]
    direction TB
    INTAKE["Intake agent, pipeline.analyze_pending"]
    FIX["1. Grok Build fixture, exact demo documents only"]
    LLM["2. AI API, optional, ANALYSIS_*"]
    RULES["3. Rules: rule_job.py, rule_cv.py, rule_planner.py"]
    GUARD["Guardrails: facts only, verbatim quotes"]
    CALL["Call engine, voice/session.py"]
    PROFILE["Profile builder: fact profile with quotes"]
    INTAKE --> FIX --> LLM --> RULES --> GUARD
    GUARD --> CALL
    CALL --> PROFILE
  end

  API --> INTAKE
  CAND["Candidate browser"] -->|"call/token"| UI
  UI -->|"ws/call"| CALL
  CALL --> TEXT["VOICE_PROVIDER=text: scripted browser interviewer, websocket ws/call"]
  CALL --> MAZED["VOICE_PROVIDER=mazed: Mazed Percept-1 in LiveKit room, livekit_agent.py, microphone only"]
  PROFILE --> DEC{"HR decision"}
  DEC -->|"invite"| MSG["Prepared message stub, never sent automatically"]
  DEC -->|"pool"| MSG
  DEC -->|"reject"| MSG
  API -.-> LF["Langfuse tracing, optional"]
  CALL -.-> LF
```

### Status of an application

```text
NEW -> PLANNED -> CALL_SENT -> IN_CALL -> COMPLETED -> PROFILE_READY -> HR_DECIDED
```

If the candidate does not answer, the status becomes `NO_ANSWER` and the call is retried, at most 2 times.

If the candidate does not consent, the call ends at once, no further question is asked, no profile is built, and the application is put on hold (`ON_HOLD`).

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
| [docs/architecture.md](docs/architecture.md) | Architecture and status diagrams. |
| [GROK_BUILD_PLAN.md](GROK_BUILD_PLAN.md) | Coordination and the mode without an API key. |
| [TEAM_BRIEFING_DE.md](TEAM_BRIEFING_DE.md) | Team briefing in German. |

## Team

Built at the Grok Build Hackathon Vienna (WU Wien) on 18 December 2026.

| Contributor | GitHub |
|---|---|
| Dominik Kravecas | [@domatil](https://github.com/domatil) |
| bubbleboybtw | [@bubbleboybtw](https://github.com/bubbleboybtw) |
| WallstreetLeo | [@WallstreetLeo](https://github.com/WallstreetLeo) |
