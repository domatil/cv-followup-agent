# Agent-Integration (P1 / P2)

Das Follow-Up Terminal ist die HR-Oberfläche. Der Call-Agent (FastAPI + Mazed/LiveKit oder Browser-Fallback) dockt über ein festes HTTP-Kontrakt an.

## Zwei Betriebsarten

| Modus | Wann | Konfiguration |
|-------|------|----------------|
| **Sample** | Terminal allein, Demo ohne Backend | `NEXT_PUBLIC_API_BASE` leer → lokale `/api/*` |
| **Backend** | Call-Agent läuft | `NEXT_PUBLIC_API_BASE=/terminal` (Next proxyt FastAPI) |

Im Backend-Modus spricht die UI dieselben Pfade wie lokal, über den Next-Proxy auf diesem Origin. Pfade und JSON-Shapes müssen 1:1 passen. Der Browser bleibt auf dem Terminal-Origin.

## Pflicht-Endpoints (Call-Agent muss liefern)

Typen: `src/lib/types.ts` (Source of Truth). Nicht brechen - erweitern ok.

| Method | Path | Zweck |
|--------|------|--------|
| `GET` | `/candidates` | Liste `Candidate[]` |
| `GET` | `/candidates/{id}` | Ein `Candidate` (id oder slug) |
| `POST` | `/candidates/{id}/reload` | NEW → PLANNED + Plan (Preprocessing) |
| `POST` | `/candidates/{id}/call` | CallSession anlegen. Body optional: `{ allowFallback?: boolean, providerPreference?: "auto"\|"mazed"\|"text" }` |
| `GET` | `/calls/{callId}` | CallSession poll (Statusmaschine unten) |
| `GET` | `/candidates/{id}/events` | `ActivityEvent[]` |
| `GET` | `/health` | `{ ok: true, … }` |

Optional, aber empfohlen (Terminal nutzt sie schon):

| Method | Path | Zweck |
|--------|------|--------|
| `POST` | `/candidates/{id}/decide` | Vorentscheid invite/reject/pool |
| `GET/POST` | `/candidates/{id}/notes` | Interne Notizen |
| `POST` | `/candidates/{id}/ack-open-points` | Offene Punkte bestätigt |
| `GET` | `/candidates/{id}/neighbors` | `{ prevId, nextId }` |
| `GET` | `/jobs` | Stellenliste |
| `POST` | `/intake` | Bewerbungseingang |

Maschine-lesbar: `GET /api/contract` am Terminal (Sample) bzw. denselben Katalog im FastAPI spiegeln.

## Call-Statusmaschine

```
created | waiting → connecting → in_progress → processing → completed
                                              ↘ failed | no_consent | abandoned
```

Nach `completed` muss `GET /candidates/{id}` ein `profile` (Fakten, Quotes, openPoints) und Status `PROFILE_READY` liefern. Kein Score-Feld.

`CallSession.provider`: `"mazed" | "text" | "stub"`.  
`candidateCallUrl`: absolute oder relative URL zur Kandidaten-Anrufseite.

## Terminal ← Agent Callbacks (optional)

Wenn der Agent das Gespräch führt und das Terminal (Sample) den HR-Stand halten soll, pusht der Agent Events:

| Method | Path am Terminal | Header |
|--------|------------------|--------|
| `POST` | `/api/agent/call-events` | `X-Agent-Secret: <AGENT_WEBHOOK_SECRET>` (**pflicht**) |
| `POST` | `/api/agent/profile` | gleich |

Ohne gesetztes `AGENT_WEBHOOK_SECRET` antworten die Callbacks mit `401`.  
`candidateCallUrl` darf nur `http(s):` oder ein relativer App-Pfad (`/…`) sein.

### `POST /api/agent/call-events`

```json
{
  "callId": "call-…",
  "candidateId": "cand-…",
  "status": "in_progress",
  "message": "optional",
  "planProgress": { "current": 2, "total": 5 },
  "candidateConnected": true,
  "finishReason": null
}
```

### `POST /api/agent/profile`

```json
{
  "candidateId": "cand-…",
  "callId": "call-…",
  "profile": { /* CandidateProfile aus types.ts */ },
  "status": "PROFILE_READY"
}
```

## Env (Terminal)

Siehe `.env.example`.

```bash
NEXT_PUBLIC_API_BASE=/terminal # leer = Sample; /terminal = FastAPI über Next
BACKEND_ORIGIN=http://127.0.0.1:8000  # nur Server, next.config.ts
AGENT_WEBHOOK_SECRET=          # Pflicht für /api/agent/* (sonst 401)
```

## Env (Call-Agent, Referenz)

```bash
MAZED_API_KEY=
LIVEKIT_URL=
LIVEKIT_API_KEY=
LIVEKIT_API_SECRET=
VOICE_PROVIDER=mazed           # oder text
LANGFUSE_*                     # optional
# Wenn Agent zurück ins Terminal pusht:
TERMINAL_CALLBACK_URL=http://127.0.0.1:4317
AGENT_WEBHOOK_SECRET=          # gleicher Wert wie Terminal
```

## Checkliste für P1 / P2

1. FastAPI liefert die Pflicht-Endpoints mit Shapes aus `types.ts`.
2. Terminal: `NEXT_PUBLIC_API_BASE=/terminal`, dann `GET http://localhost:4317/terminal/health` und `GET http://localhost:4317/terminal/candidates` prüfen.
3. Anruf: UI → `POST …/call` → Poll `GET …/calls/{id}` → nach Ende Profil auf Candidate.
4. Keine Fit-/Score-Felder in Responses.
5. Secrets nur in Env, nie im Repo.

## Demo ohne Backend

Sample-Runtime mockt den Anruf (~9s bis `PROFILE_READY`). Damit kann HR den Restfluss testen, bevor Mazed live ist.
