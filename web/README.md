# Follow-Up Terminal

HR-Arbeitsplatz für den CV Follow-Up Agent (Grok Build Hackathon Vienna).

Recruiters führen Bewerbungen vom Eingang bis zur Einstellung. Nach dem Follow-up-Anruf sehen sie nur Fakten und Zitate - keine Scores. Menschen entscheiden.

## Ablauf (Sample)

1. **Stellen** - offene Anforderungen mit Requirements-Version  
2. **Eingang** - Bewerbung manuell erfassen (Duplikat-Hinweis)  
3. **Pipeline** - Triage, Vorverarbeitung, Anruf-Stub  
4. **Profil** - Fakten, offene Punkte, Vorentscheid (Einladen / Absagen / Pool)  
5. **Kommunikation** - E-Mail-Vorlagen als Stub + Audit  
6. **Interview** - Termin planen, Outcome festhalten  
7. **Angebot** - Entwurf → senden → Zusage → Einstellung  

## Run locally

From the repo root, after `npm install` in this folder:

```bash
scripts/dev.sh
```

Open [http://localhost:4317](http://localhost:4317).

## Agent andocken (P1 / P2)

1. Pflicht-Endpoints + JSON-Shapes: [INTEGRATION.md](INTEGRATION.md)
2. Typen: `src/lib/types.ts` · Katalog: `GET /api/contract`
3. `NEXT_PUBLIC_API_BASE=/terminal`. Next proxies FastAPI. The browser stays on this origin.
4. Optional Callbacks: `POST /api/agent/call-events`, `POST /api/agent/profile`  
   Beispiele: `fixtures/agent/*.example.json`

## Docs

- [INTEGRATION.md](INTEGRATION.md)
- [PRODUCT.md](PRODUCT.md)
- [TEAM_BRIEFING_DE.md](TEAM_BRIEFING_DE.md)
- [GROK_BUILD_PLAN.md](GROK_BUILD_PLAN.md)

## Design

Richtung und Tokens: [DESIGN.md](DESIGN.md) (Kanon + Awwwards-Prinzipien). Software-UI: Systemschrift, OKLCH-Neutrale, Tinten-Teal.

## Hard rules

- No fit, score, rating, or recommendation in UI or copy
- No tone or emotion analysis
- No questions about age, family, religion, health, or origin
- Secrets only in env files, never in source
