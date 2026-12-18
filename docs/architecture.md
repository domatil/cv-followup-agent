# Architecture

## Components and data flow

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

## Status flow

```mermaid
stateDiagram-v2
  [*] --> NEW
  NEW --> PLANNED
  PLANNED --> CALL_SENT
  CALL_SENT --> IN_CALL
  IN_CALL --> COMPLETED: consent given
  IN_CALL --> ON_HOLD: no consent, call ended, no profile
  COMPLETED --> PROFILE_READY
  PROFILE_READY --> HR_DECIDED
  HR_DECIDED --> INVITED: invite
  HR_DECIDED --> POOLED: pool
  HR_DECIDED --> REJECTED: reject
```

## How a request flows

The browser only talks to the Next.js Terminal on port 4317. It proxies `/terminal`, `/call`, `/static` and `/ws` to FastAPI on 127.0.0.1:8000, which stores everything in SQLite. A candidate opens the link `/call/token`; the call engine runs the question plan, either with the scripted browser interviewer or with Mazed Percept-1 in a LiveKit room (microphone only). After the call the profile builder writes a fact profile with the candidate's own quotes. HR decides to invite, pool or reject. The software only prepares a message and never sends it, and it never scores or ranks anyone.

## Order of analysis

For every application the intake agent (`pipeline.analyze_pending`) tries three sources in order: a Grok Build fixture, which matches only the exact demo documents; then an optional AI API configured with `ANALYSIS_*`; then the rule-based readers (`rule_job.py`, `rule_cv.py`, `rule_planner.py`). An API error falls back to rules, and guardrails check every result.

## Deutsch

Der Browser spricht nur mit dem Next.js-Terminal auf Port 4317. Dieses leitet `/terminal`, `/call`, `/static` und `/ws` an FastAPI auf 127.0.0.1:8000 weiter, das alles in SQLite speichert. Bewerberinnen und Bewerber öffnen den Link `/call/token`; die Anruf-Engine führt den Fragenplan aus, entweder mit dem skriptgesteuerten Browser-Interviewer oder mit Mazed Percept-1 in einem LiveKit-Raum (nur Mikrofon). Nach dem Anruf erstellt der Profil-Builder ein Faktenprofil mit wörtlichen Zitaten der Person. HR entscheidet über Einladen, Talentpool oder Absage. Die Software bereitet nur eine Nachricht vor, versendet sie nie automatisch und bewertet oder reiht niemanden.

Für jede Bewerbung prüft der Intake-Agent (`pipeline.analyze_pending`) drei Quellen der Reihe nach: ein Grok-Build-Fixture, das nur auf die exakten Demo-Dokumente passt; dann eine optionale KI-API, die Sie über `ANALYSIS_*` konfigurieren; zuletzt die regelbasierten Leser (`rule_job.py`, `rule_cv.py`, `rule_planner.py`). Bei einem API-Fehler greifen die Regeln, und die Guardrails prüfen jedes Ergebnis.
