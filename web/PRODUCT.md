# Follow-Up Terminal - Product direction

## One line

HR ERP workstation for hiring: jobs, applications, fact-only follow-up calls, human decisions, audit. The voice agent is a module inside it.

## Positioning (Hackathon)

- **For:** Recruiters / HR ops
- **Not:** Candidate portal, scoring ATS, emotion analysis
- **Promise:** Clarify unclear CV facts with a short call, then HR decides invite / reject / pool with evidence and quotes
- **Integration:** Terminal owns the HR record; call agent (LiveKit / Percept-1 or browser fallback) plugs in via API

## End-to-end flow

Bewerbungseingang → Triage → Sichtung → Follow-up-Klärung → Vorentscheid → Interview → Angebot → Einstellung / Absage / Pool

## ERP module map

| Module | Role | Status |
|--------|------|--------|
| Dashboard | Stage counts, my queue | Done |
| Jobs / Stellen | Requisitions, requirement versions | Done |
| Eingang | Manual intake, incomplete, duplicates | Done |
| Pipeline | Application queue, filters, readiness | Done |
| Bewerbung | Profile, blockers, decide, notes, tabs | Done |
| Follow-up Anruf | Link, lifecycle, provider, refresh | Stub + ready for Mazed |
| Kommunikation | Invite / reject / offer stubs + audit | Done |
| Interview | Schedule, outcome, HM notes | Done |
| Angebot | Draft → send → accept → hire | Done |
| Talentpool | Pooled applications | Done |
| Einstellungen | Reason codes, templates, agent seam | Done |
| Agent seams | Contract, `/api/contract`, callbacks, env | Ready - see INTEGRATION.md |

## Hard rules (always)

- No fit score, ranking, or automated reject
- Facts and quotes only; humans decide
- No tone/emotion analysis
- No protected-topic questions
- Keys only in env

## Design

Functional first. Visual design last.
