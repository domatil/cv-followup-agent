# AGENTS.md: run CV Follow-Up Agent end to end

This file is for coding agents (Claude Code, Grok Build, Cursor, Codex and similar). Follow it top to bottom and
you get the whole app running on one address, http://localhost:4317, with demo data, tests green and a call you
can try. Humans can follow it too.

## What this is (30 seconds)

An HR tool. It reads a job posting and a CV, finds what is unclear (date gaps, vague skills, contradictions),
prepares a few questions and lets an AI assistant ask them in a short **audio only** call. HR then sees a
fact-only profile with the candidate's own quotes and decides (invite, reject, pool). The software never decides.

| Part | Tech | Where |
|---|---|---|
| Brain (API, data, rules, call engine) | Python 3.12, FastAPI, SQLite (SQLModel) | `backend/`, port 8000, loopback only |
| HR UI ("Terminal") | Next.js 16, React 19, Tailwind 4 | `web/`, port 4317, **the only address to open** |
| Live call (optional) | Mazed Percept-1 inside a LiveKit room | `backend/app/voice/livekit_agent.py` |
| Browser call fallback | Chrome speech or typing, scripted interviewer | `backend/app/static/call/` |
| Demo data | 3 jobs, 39 fictional candidates in every stage | `seed/` |
| Backup UI | Streamlit | `frontend/` |

Next.js proxies `/terminal`, `/call`, `/static`, `/ws` and a few more paths to FastAPI, so the browser only talks to
port 4317. By default the app calls **no LLM API**: the demo documents are precomputed into `fixtures/` by Grok Build,
everything else is read by rules. An AI API is optional (section 10b).

## Hard rules (never break them)

1. **Facts only.** No score, rating, ranking, "fit", recommendation or automatic rejection anywhere: code, prompts,
   UI text, API fields, reason codes.
2. **No tone, emotion or confidence analysis.** Only the content of answers.
3. **No protected data.** Never ask about or store age, birth date, photo, family, children, pregnancy, marital
   status, religion, health, disability, ethnicity, nationality or origin.
4. **Audio only.** No screen sharing, no camera, no screenshots, no visual evidence. The LiveKit token publishes the
   microphone only.
5. **Secrets.** Keys live only in `.env` (gitignored). Never open, print, log, commit or paste `.env` or any key.
   If a key is needed, ask the human to put it into `.env` themselves.
6. **No em dashes** in any text you write.
7. **Git.** Work on `main`, do not create branches unless asked. Commits carry only the repo's configured author;
   do not add `Co-authored-by` or similar trailers. Do not rewrite pushed history.

## 1. Check prerequisites

Run these and stop with a clear message to the human if one fails. Ask before installing system software.

```bash
python3.12 --version   # 3.12.x required (3.11 works; 3.14 is NOT supported by some packages)
node --version         # >= 20.9 (Next.js 16)
npm --version
git --version
curl --version | head -1
```

macOS: `brew install python@3.12 node` if missing (ask first).

## 2. Set up once

From the repo root:

```bash
python3.12 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
(cd web && npm install)
[ -f .env ] || cp .env.example .env
[ -f web/.env.local ] || cp web/.env.example web/.env.local
```

Always call the venv binaries directly (`.venv/bin/python`, `.venv/bin/pip`). Do not rely on `python` or `pip` on
PATH. If `.venv/bin/pip` reports a Python other than 3.12, the venv is broken: recreate it with
`python3.12 -m venv --clear .venv` and install again.

Windows (Git Bash): use `.venv/Scripts/python` and `.venv/Scripts/pip` instead of `.venv/bin/...`.

`.env` defaults are enough for everything except the live Percept-1 call:

| Key | Needed for | Default |
|---|---|---|
| `VOICE_PROVIDER` | `text` = browser call, `mazed` = Percept-1 | `text` |
| `PUBLIC_BASE_URL` | call links in emails and UI | `http://localhost:4317` |
| `MAZED_API_KEY`, `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | Percept-1 only | empty |
| `ANALYSIS_API_KEY`, `ANALYSIS_BASE_URL`, `ANALYSIS_MODEL` | optional AI analysis of CVs and plans (section 10b) | empty (rules) |
| `LANGFUSE_*` | tracing only | empty (tracing off) |

To check which keys are set without printing them:

```bash
for k in VOICE_PROVIDER MAZED_API_KEY LIVEKIT_URL LIVEKIT_API_KEY LIVEKIT_API_SECRET; do
  v=$(grep -E "^$k=" .env | cut -d= -f2-); [ -n "$v" ] && echo "$k: set" || echo "$k: empty"; done
```

## 3. Verify the code before running it

```bash
.venv/bin/python -m pytest -q tests      # all tests must pass (about 50)
.venv/bin/python -m tools.validate       # fixtures, plan limits, demo texts: must end with "OK"
```

## 4. Load the demo data

```bash
.venv/bin/python -m seed.seed --reset            # 3 jobs, 39 fictional candidates in all stages
.venv/bin/python -m seed.seed --reset --minimal  # only the original job and 3 candidates
```

`--reset` wipes the local database (`data/app.db`). Run it before every demo so every candidate is back in its
starting stage. The three original candidates (Lena Hofbauer, Marek Novak, Sofia Marin) have real call plans and
are the ones to call in a demo.

## 5. Start everything

```bash
scripts/dev.sh
```

It starts the API on 127.0.0.1:8000, the Percept-1 worker (only when `VOICE_PROVIDER=mazed`) and the Terminal on
localhost:4317, prefixes logs with `[api]`, `[agent]`, `[web]`, and prints `Open http://localhost:4317` when ready.
Ctrl+C stops all of it. If you run it as a background task, keep it running and read its log for that line.

Stop a leftover stack (only this repo's processes on 8000 and 4317):

```bash
scripts/stop.sh
```

## 6. Check that it works

```bash
curl -s http://localhost:4317/terminal/health                 # {"ok":true,...}
curl -s http://localhost:4317/terminal/dashboard              # total 39 after a full seed
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:4317/   # 200
```

Then open http://localhost:4317 in a browser and check:

- **Start:** counts per stage, "Meine Queue".
- **Pipeline:** 39 rows, no horizontal scrolling; clicking a row fills the blue panel on the right.
- **A candidate before the call** (e.g. Marek Novak): "Lebenslauf-Analyse" (experience, skills, gaps, vague
  claims, contradictions), requirement coverage, call plan.
- **A candidate after the call** (e.g. Sarah Lechner): "Profil für HR" with facts and quotes linked to transcript
  turns, differences to the CV, logistics.
- **NEW / INCOMPLETE candidates** show the next step instead of an empty page, and "Anruf-Link" is disabled with a
  reason.

## 7. Try a call (demo flow)

1. Pipeline or candidate page of Marek Novak, Sofia Marin or Lena Hofbauer: click **Anruf-Link**.
   The app creates the call and a prepared email to the candidate (stored under "Kommunikation", never sent
   automatically; "In Mail öffnen" opens the human's mail client).
2. Open the call link (`http://localhost:4317/call/<token>`) in **Chrome** and allow the microphone.
   - `VOICE_PROVIDER=text`: the scripted interviewer speaks (Chrome speech) or you type answers. Includes a German
     part.
   - `VOICE_PROVIDER=mazed`: Percept-1 greets after 2 to 4 seconds, English only. Needs the four keys above and the
     `[agent] ... registered worker` line in the `scripts/dev.sh` log.
3. After the call the candidate page shows "Profil für HR". Acknowledge open points ("Als gelesen bestätigen"),
   choose **Einladen / Talentpool / Absagen** with a reason code, save.

API only, without a browser (useful for agents):

```bash
curl -s -X POST -H "Content-Type: application/json" -d '{"providerPreference":"text"}' \
  http://localhost:4317/terminal/candidates/2/call     # returns candidateCallUrl and the prepared email
```

## 8. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `Missing .venv` from `scripts/dev.sh` | Run step 2. |
| Port 8000 or 4317 in use | `scripts/stop.sh`, then start again. If another program holds the port, tell the human. |
| Pipeline briefly shows other names or "Sample" | `web/.env.local` missing `NEXT_PUBLIC_API_BASE=/terminal`. Copy `web/.env.example`. |
| Call link 409 "Noch keine Lebenslauf-Analyse" | Intended: NEW and INCOMPLETE candidates have no CV analysis. Use a PLANNED candidate. |
| Percept-1 silent, `Can't get local object` in the agent log | The job entrypoint must stay at module level in `livekit_agent.py`. |
| Percept-1 silent, no `registered worker` line | Keys missing in `.env` or `VOICE_PROVIDER` is not `mazed`. Restart `scripts/dev.sh` after editing `.env`. |
| Percept-1 never greets | Greeting waits for the candidate microphone; allow the mic in Chrome and wait 4 seconds. |
| LiveKit Cloud login fails | Check https://status.livekit.io. Existing keys keep working during dashboard outages. A local LiveKit server is not enough: Percept-1 must reach the server from the internet. |
| `/terminal/...` returns 404 or old fields | `scripts/dev.sh` runs uvicorn with `--reload`; if it still serves old code, restart the stack. |
| Next.js "N" dev button | Hidden on purpose (`devIndicators: false` in `web/next.config.ts`). |

## 9. Repo map

```
backend/app/
  agents/        job_parser, cv_parser, planner, profile_builder (rules), guardrails, prompts/
  api/           terminal.py (/terminal contract for the UI), livekit.py (call token), admin.py (reload)
  services/      pipeline (state machine), terminal_view (API shapes), dates (CV gaps), activity (audit)
  voice/         session.py (CallEngine), text_provider.py (browser fallback), livekit_agent.py (Percept-1)
  static/call/   candidate call page (HTML/JS)
web/             Terminal UI (Next.js). web/AGENTS.md has Next.js 16 specific rules.
seed/            seed.py, demo_jobs.py, demo_people.py, demo.py (builds CVs, plans, calls, profiles)
fixtures/        precomputed job, CV and plan JSON (written by Grok Build)
tools/           agent_task.py (prints a task for Grok Build), validate.py
tests/           pytest suite, incl. "no empty candidate page" checks
scripts/         dev.sh, stop.sh
```

Statuses: backend `NEW -> PLANNED -> CALL_SENT -> IN_CALL -> COMPLETED -> PROFILE_READY -> HR_DECIDED`; the UI shows
the finer Terminal stages (INCOMPLETE, ON_HOLD, CALL_READY, INVITED, INTERVIEW_*, OFFER_*, HIRED, WITHDRAWN).

## 10. Adding a new CV or job

New applications are analysed automatically by the **intake agent** (`pipeline.analyze_pending`): on upload, on
API start, after `seed`, via the "Wartende analysieren" button or:

```bash
.venv/bin/python -m tools.analyze_pending
```

It uses Grok Build's precomputed analysis when a fixture exists, otherwise the rule-based CV reader
(`agents/rule_cv.py`) and planner (`agents/rule_planner.py`). Candidates without a CV get a prepared email asking
for it. Only scanned PDFs without a text layer still need Grok Build.

Fixtures are used only for the exact demo documents: a CV matches a fixture only when the fixture's name is the CV's own name in its first lines and its email and an employer appear too; the job fixture only when title, company and the requirement texts match. Every other posting is read by `agents/rule_job.py`.

For those scanned PDFs:

```bash
.venv/bin/python -m tools.agent_task cv seed/cvs/<name>.pdf   # prints a task; you (the agent) write the JSON
.venv/bin/python -m tools.agent_task plan <candidate_slug>
.venv/bin/python -m tools.validate
```

Then "Neu laden" on the candidate page (or `POST /terminal/candidates/<id>/reload`).

## 10b. Let an AI agent read CVs and plan questions

Order of analysis for every application: Grok Build fixture, then AI API (if configured), then rules.

**Option A: AI API inside the app.** Put an OpenAI-compatible key into `.env` (the human does this):

```
ANALYSIS_API_KEY=...            # e.g. xAI Grok
ANALYSIS_BASE_URL=https://api.x.ai/v1
ANALYSIS_MODEL=grok-4
```

Restart `scripts/dev.sh`. New uploads and `tools.analyze_pending` then use the model with the prompts in
`backend/app/agents/prompts/`; any API error falls back to rules. Guardrails run on every result. The candidate
page shows "KI-Agent (API)". Note: CV text is then sent to that provider.

**Option B: Claude Code (or another coding agent) as the analyst, no key in the app.** Open the repo and ask:
"Follow AGENTS.md section 10b B". The agent then, for every candidate whose analysis is "rules" or missing:

1. `.venv/bin/python -m tools.agent_task cv <pdf>` and `... plan <slug>`; read the printed task and write the
   JSON files it names (a subagent per candidate is fine).
2. `.venv/bin/python -m tools.validate` must pass.
3. `POST http://localhost:4317/terminal/candidates/<id>/reload` (or "Neu laden") so the app uses the new analysis.

**Both at once (API key set and an agent working).** The order decides: an agent-written fixture always wins over the API, the API wins over rules. The agent only touches candidates whose analysis is "rules" or missing, so it never overwrites an API analysis. If the API fails for a candidate, it falls back to rules and the agent can redo it.

## 11. Definition of Done

A change is done when all of this is true:

1. `.venv/bin/python -m pytest -q tests` passes. Add a test that checks real content through `/terminal/...`, not
   only status codes. Extend `out["empty"]` in `tests/test_demo_data.py` when you add a page or field.
2. `.venv/bin/python -m seed.seed --reset`, open http://localhost:4317 and look at the changed page for one
   candidate per affected stage.
3. `cd web && npx tsc --noEmit -p . && npx eslint <changed files>` pass.
4. `.venv/bin/python -m tools.validate` passes.
5. Report what you checked. Then commit on `main` with a short message, no attribution trailers.
