# CV Follow-Up Agent
AI voice agent that replaces the first-round HR phone screen. It reads the job posting and the CV, finds what is unclear or missing, calls the candidate (browser call link) and asks targeted follow-up questions. Output: an enriched, fact-only candidate profile for HR.
[English](#english) · [Deutsch](#deutsch)
**Core principle:** the agent never scores, ranks, filters or rejects. It only collects and clarifies facts. No tone/emotion analysis. Every decision is a manual HR action.
AI voice agent for the first HR phone screen. It reads the job and the CV, finds gaps, calls the candidate via a browser link, and returns a fact-only profile. HR decides. The agent never scores.
## Run
---
Setup once, from the repo root:
## English
### What it does
1. Parse job posting and CV.
2. Plan targeted follow-up questions (unclear dates, vague skills, missing logistics).
3. Call the candidate through a browser link.
4. Build an enriched profile with quotes verified against the transcript.
HR then invites, pools, or rejects. That step is always manual.
### Hard rules
| Allowed | Not allowed |
| --- | --- |
| Collect and clarify facts | Score, rank, filter, or reject |
| Quote the transcript | Tone or emotion analysis |
| Show CV vs clarified differences | Auto-invite or auto-reject |
| Drop protected topics | Age, family, children, religion, health, ethnicity, origin |
Every hiring decision stays with a human.
### Run
One-time setup from the repo root:
```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

[3 lines collapsed]

python -m seed.seed --reset
```
In `.env`, call links use the Terminal:
In `.env`:
```bash
PUBLIC_BASE_URL=http://localhost:4317
```
Start API, the LiveKit worker when `VOICE_PROVIDER=mazed`, and the Terminal:
Start the stack (API, Terminal, and LiveKit worker when `VOICE_PROVIDER=mazed`):
```bash
scripts/dev.sh
```
Open [http://localhost:4317](http://localhost:4317/). That is the only address. Next proxies FastAPI, which listens on `127.0.0.1:8000`. Ctrl+C stops the stack. `scripts/stop.sh` stops the same processes by port.
Open **[http://localhost:4317](http://localhost:4317/)** — that is the only address for the Terminal. Next proxies FastAPI on `127.0.0.1:8000`. Stop with Ctrl+C or `scripts/stop.sh`.
`VOICE_PROVIDER=text` uses the browser call page (speech or typing). `VOICE_PROVIDER=mazed` uses Percept-1 through LiveKit. The call page still loads from `http://localhost:4317/call/`.
```bash
.venv/bin/python -m pytest -q tests
```
| `VOICE_PROVIDER` | Behaviour |
| --- | --- |
| `text` | Browser call page (speech or typing) |
| `mazed` | Percept-1 via LiveKit |
Call page in both modes: `http://localhost:4317/call/`.
<details>
<summary>Streamlit backup (not the Terminal)</summary>
Streamlit talks to FastAPI directly. Do not open it instead of port 4317.
```bash
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
cd frontend && ../.venv/bin/streamlit run Plans.py --server.address 127.0.0.1
```
</details>
### Demo (Sofia Marin)
1. Seed and start: `python -m seed.seed --reset` → `scripts/dev.sh` → open [http://localhost:4317](http://localhost:4317/).
2. Pipeline: 3 jobs, 39 fictional candidates. Open **Sofia Marin** — CV gap 2024, “4 years” vs dates, vague skills, planned questions.
3. Create **Call link** — opens call + prepared candidate email. Use Chrome.
4. Answer as Sofia (audio): gap, years claim, Python analysis in words, start date.
5. Candidate page: fact-only profile, quotes linked to transcript, CV differences. HR notes open points and decides (invite / pool / reject). No score on any screen.
### Status flow
```
NEW → PLANNED → CALL_SENT → IN_CALL → COMPLETED → PROFILE_READY → HR_DECIDED
                                                      ↑
                              NO_ANSWER → retry (max 2)
```
### Pipeline modules
| Step | Module | Output |
| --- | --- | --- |
| 1 | `agents/job_parser.py` | `schemas/job.py` |
| 2 | `agents/cv_parser.py` | `schemas/cv.py` (gaps in `services/dates.py`; protected data dropped) |
| 3 | `agents/planner.py` | `schemas/plan.py` (guardrail drops protected questions) |
| 4 | `voice/session.py` | CallEngine: prompt, tools, transcript (`voice/` providers) |
| 5 | `agents/profile_builder.py` | `schemas/profile.py` (quotes checked against transcript) |
| 6 | `frontend/` | Plans, Dashboard (fact filters), Candidate (CV vs clarified) |
### Docs
- [AGENTS.md](AGENTS.md) — setup, hard rules, checks, Definition of Done
- [GROK_BUILD_PLAN.md](GROK_BUILD_PLAN.md) — coordination, no-API-key mode
- [TEAM_BRIEFING_DE.md](TEAM_BRIEFING_DE.md) — team briefing (German)
### Team
Grok Build Hackathon Vienna (WU Wien), 18 December 2026.
| Contributor | GitHub |
| --- | --- |
| Dominik Kravecas | [@domatil](https://github.com/domatil) |
| bubbleboybtw | [@bubbleboybtw](https://github.com/bubbleboybtw) |
| WallstreetLeo | [@WallstreetLeo](https://github.com/WallstreetLeo) |
---
## Deutsch
### Was es tut
1. Stellenanzeige und Lebenslauf lesen.
2. Gezielte Nachfragen planen (unklare Daten, vage Skills, fehlende Logistik).
3. Kandidat:in über einen Browser-Link anrufen.
4. Ein angereichertes Profil bauen — nur Fakten, mit Zitaten aus dem Transkript.
HR lädt ein, legt in den Pool oder sagt ab. Das ist immer eine manuelle Entscheidung.
### Harte Regeln
