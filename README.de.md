[English](README.md) | **Deutsch**

# CV Follow-Up Agent

Ein Sprachagent, der das erste Telefoninterview der Personalabteilung übernimmt. Er liest Stellenausschreibung und Lebenslauf, findet Unklares und Fehlendes und ruft die Bewerberin oder den Bewerber über einen Anruf-Link im Browser an. Im Gespräch stellt er nur die Rückfragen, die für diese Stelle zählen. HR bekommt ein Bewerberprofil zurück, das ausschließlich Fakten enthält.

## Was er tut

1. Er liest Stellenausschreibung und Lebenslauf.
2. Er plant gezielte Rückfragen: unklare Daten, vage Fähigkeiten, fehlende Rahmendaten wie der Starttermin.
3. Er ruft die Person über einen Link im Browser an.
4. Er erstellt ein erweitertes Profil. Jedes Zitat darin wird gegen das Transkript geprüft.

Danach lädt HR ein, legt die Bewerbung in den Pool oder sagt ab. Dieser Schritt passiert immer von Hand.

## Feste Regeln

Der Agent sammelt und klärt Fakten. Mehr tut er nicht.

| Erlaubt | Nicht erlaubt |
|---|---|
| Fakten sammeln und klären | Bewerten, reihen, filtern oder ablehnen |
| Aus dem Transkript zitieren | Tonfall, Stimme oder Emotionen analysieren |
| Unterschiede zwischen Lebenslauf und geklärten Fakten zeigen | Automatisch einladen oder absagen |
| Geschützte Themen streichen | Fragen zu Alter, Familie, Kindern, Religion, Gesundheit, ethnischer Zugehörigkeit oder Herkunft |

Jede Personalentscheidung bleibt bei einem Menschen.

## So sieht es aus

![Demo: Pipeline, Lebenslauf-Analyse, ein Gespräch im Browser und das Faktenprofil für HR](docs/demo/demo.gif)

Ganzes Video: [docs/demo/demo.mp4](docs/demo/demo.mp4) (75 Sekunden, beschleunigt, ohne Ton). Das Gespräch im Video wird im Browser-Ersatzmodus getippt; mit Percept-1 läuft derselbe Plan als Sprachanruf.

| Start | Pipeline |
|---|---|
| ![Startseite mit Zahlen je Phase und der eigenen Queue](docs/screenshots/01-start.png) | ![Pipeline mit 39 Demo-Bewerbungen und Seitenpanel](docs/screenshots/02-pipeline.png) |
| **Vor dem Gespräch:** Lebenslauf-Analyse und Gesprächsplan | **Nach dem Gespräch:** Profil für HR mit Zitaten |
| ![Lebenslauf-Analyse von Marek Novak mit Lücken, vagen Angaben und vorbereiteten Fragen](docs/screenshots/03-cv-analysis.png) | ![Profil von Sarah Lechner mit offenen Punkten und Zitaten, die auf Stellen im Transkript verweisen](docs/screenshots/04-hr-profile.png) |

## Inhalt

1. [So sieht es aus](#so-sieht-es-aus)
2. [Schnellstart](#schnellstart)
3. [Einstellungen](#einstellungen)
4. [Tests](#tests)
5. [Streamlit als Ersatzoberfläche](#streamlit-als-ersatzoberfläche)
6. [So funktioniert es](#so-funktioniert-es)
7. [Demo in fünf Schritten](#demo-in-fünf-schritten)
8. [Weitere Dokumente](#weitere-dokumente)
9. [Team](#team)

## Schnellstart

Sie brauchen Python 3.12 sowie Node.js ab 20.9 mit npm. Alle Befehle laufen im Hauptordner des Repositorys.

**1. Einmal einrichten**

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cd web && npm install && cd ..
cp .env.example .env
cp web/.env.example web/.env.local
python -m seed.seed --reset
```

Der letzte Befehl füllt die Datenbank mit Demodaten: 3 Stellen und 39 erfundene Bewerbungen.

**2. Starten**

```bash
scripts/dev.sh
```

Das startet die API, das Terminal (die Weboberfläche) und, wenn `VOICE_PROVIDER=mazed` gesetzt ist, den LiveKit-Worker.

**3. Öffnen**

Öffnen Sie http://localhost:4317. Das ist die einzige Adresse, die Sie brauchen. Das Terminal leitet API-Anfragen an FastAPI weiter, das auf `127.0.0.1:8000` läuft.

**4. Beenden**

Drücken Sie Strg+C im selben Terminalfenster. Laufen danach noch Prozesse, beendet `scripts/stop.sh` sie über ihre Ports.

## Einstellungen

Alle Werte stehen in `.env`. Schlüssel gehören nur in `.env`: Eine Person trägt sie ein, sie werden nie committet.

| Variable | Wert | Bedeutung |
|---|---|---|
| `PUBLIC_BASE_URL` | `http://localhost:4317` | Grundadresse für Anruf-Links. Muss auf das Terminal zeigen, nicht auf die API. |
| `VOICE_PROVIDER` | `text` | Gespräch im Browser per Sprache oder Tippen. Kein Sprachdienst nötig. |
| `VOICE_PROVIDER` | `mazed` | Gespräch über Percept-1 via LiveKit. `scripts/dev.sh` startet dann zusätzlich den LiveKit-Worker. |

| `MAZED_API_KEY` | Schlüssel | Nur für `VOICE_PROVIDER=mazed`, den Live-Anruf mit Percept-1. |
| `LIVEKIT_URL` | URL | Nur für `VOICE_PROVIDER=mazed`. |
| `LIVEKIT_API_KEY` | Schlüssel | Nur für `VOICE_PROVIDER=mazed`. |
| `LIVEKIT_API_SECRET` | Geheimnis | Nur für `VOICE_PROVIDER=mazed`. |
| `ANALYSIS_API_KEY` | Schlüssel | Optional. KI-Analyse von Lebensläufen und Fragenplänen. Leer bedeutet regelbasierte Analyse. |
| `ANALYSIS_BASE_URL` | URL | Optional. OpenAI-kompatible Adresse für die KI-Analyse. |
| `ANALYSIS_MODEL` | Modellname | Optional. Modell für die KI-Analyse. |

In beiden Fällen lädt die Anrufseite von `http://localhost:4317/call/<token>`.

## KI-Analyse: API oder Coding-Agent

Reihenfolge bei jeder Bewerbung: die vorberechnete Grok-Build-Fixture (nur für genau die Demo-Dokumente), dann die KI-API, wenn ein Schlüssel gesetzt ist, dann Regeln.

**Option A: API.** Tragen Sie einen OpenAI-kompatiblen Schlüssel in `.env` ein, zum Beispiel:

```
ANALYSIS_API_KEY=...
ANALYSIS_BASE_URL=https://api.x.ai/v1
ANALYSIS_MODEL=grok-4
```

Starten Sie `scripts/dev.sh` neu. Bei API-Fehlern greifen die Regeln, die Schutzregeln laufen bei jedem Ergebnis, und die Bewerberseite zeigt „KI-Agent (API)“. Hinweis: Der Lebenslauftext wird dann an diesen Anbieter gesendet.

**Option B: Coding-Agent (Claude Code, Grok Build).** Kein Schlüssel in der App. Öffnen Sie das Repository und bitten Sie den Agenten: „Follow AGENTS.md section 10b B“. Er schreibt die Analysedateien mit `python -m tools.agent_task`, prüft sie mit `python -m tools.validate` und lädt die Bewerbung neu.

**Beides zugleich.** Dateien des Agenten haben Vorrang vor der API, die API hat Vorrang vor den Regeln. Der Agent bearbeitet nur Bewerbungen, die per Regeln oder noch gar nicht analysiert wurden, und überschreibt daher nie ein API-Ergebnis.

## Tests

```bash
.venv/bin/python -m pytest -q tests
.venv/bin/python -m tools.validate
```

`tools.validate` muss mit „OK“ enden.

## Streamlit als Ersatzoberfläche

<details>
<summary>Befehle anzeigen</summary>

Eine zweite Oberfläche für den Fall, dass das Terminal nicht verfügbar ist. Sie spricht direkt mit FastAPI und ersetzt nicht die Adresse oben.

```bash
.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
cd frontend && ../.venv/bin/streamlit run Plans.py --server.address 127.0.0.1
```

</details>

## So funktioniert es

### Architektur

Der Browser spricht nur mit dem Next.js-Terminal auf Port 4317, das an FastAPI auf 127.0.0.1:8000 weiterleitet. Mehr dazu und das Statusdiagramm: [docs/architecture.md](docs/architecture.md).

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

### Status einer Bewerbung

```text
NEW -> PLANNED -> CALL_SENT -> IN_CALL -> COMPLETED -> PROFILE_READY -> HR_DECIDED
```

Hebt niemand ab, wechselt der Status auf `NO_ANSWER` und der Anruf wird wiederholt, höchstens 2 Mal.

Stimmt die Person nicht zu, endet das Gespräch sofort: keine weitere Frage, kein Profil, die Bewerbung steht auf „Pausiert“ (`ON_HOLD`).

### Schritte und Dateien

| Schritt | Datei | Ergebnis | Detail |
|---|---|---|---|
| 1. Stelle lesen | `agents/job_parser.py` | `schemas/job.py` | Nimmt Ausschreibungstext oder eine URL. |
| 2. Lebenslauf lesen | `agents/cv_parser.py` | `schemas/cv.py` | Liest den PDF-Text. Lücken im Lebenslauf berechnet `services/dates.py`. Geschützte Daten werden verworfen. |
| 3. Fragen planen | `agents/planner.py` | `schemas/plan.py` | Eine Schutzregel streicht Fragen zu geschützten Themen. Keine Bildschirmfreigabe. |
| 4. Gespräch führen | `voice/session.py` | Transkript | `CallEngine` mit Systemprompt und Werkzeugen. Die Sprachanbieter liegen in `voice/`. |
| 5. Profil erstellen | `agents/profile_builder.py` | `schemas/profile.py` | Jedes Zitat wird gegen das Transkript geprüft. |
| 6. HR zeigen | `frontend/` | Oberfläche | Seiten: Plans, Dashboard (Faktenfilter), Candidate (Lebenslauf neben geklärten Fakten, Zitate mit dem Transkript verknüpft). |

## Demo in fünf Schritten

1. **Starten:** `.venv/bin/python -m seed.seed --reset` ausführen, dann `scripts/dev.sh`, dann http://localhost:4317 öffnen.
2. **Pipeline ansehen:** 3 Stellen, 39 erfundene Bewerbungen in allen Phasen. Öffnen Sie Sofia Marin. Die Lebenslauf-Analyse zeigt drei offene Punkte: eine Lücke 2024, „4 Jahre“ Erfahrung, die nicht zu den Daten passen, und vage Angaben zu Fähigkeiten. Darunter stehen die geplanten Fragen.
3. **Anruf anlegen:** Klicken Sie auf „Anruf-Link“. Die App legt den Anruf und eine vorbereitete E-Mail an die Bewerberin an. Öffnen Sie den Link in Chrome.
4. **Gespräch führen:** Eine Person aus der Jury antwortet als Sofia, nur per Sprache. Themen: die Lücke, die 4 Jahre, eine Python-Analyse in eigenen Worten, der mögliche Starttermin.
5. **Ergebnis prüfen:** Die Bewerberseite zeigt das Profil aus reinen Fakten. Jedes Zitat führt zu seiner Stelle im Transkript, Abweichungen zum Lebenslauf sind markiert. HR bestätigt die offenen Punkte und entscheidet: einladen, Pool oder absagen. Eine Punktzahl gibt es nirgends.

## Weitere Dokumente

| Datei | Inhalt |
|---|---|
| [AGENTS.md](AGENTS.md) | Für Coding-Agenten: Einrichtung, feste Regeln, alles starten und prüfen, Definition of Done. |
| [docs/architecture.md](docs/architecture.md) | Architektur- und Statusdiagramme. |
| [GROK_BUILD_PLAN.md](GROK_BUILD_PLAN.md) | Abstimmung im Team und der Modus ohne API-Schlüssel. |
| [TEAM_BRIEFING_DE.md](TEAM_BRIEFING_DE.md) | Team-Briefing auf Deutsch. |

## Team

Entstanden beim Grok Build Hackathon Vienna (WU Wien) am 18. Dezember 2026.

| Mitwirkende | GitHub |
|---|---|
| Dominik Kravecas | [@domatil](https://github.com/domatil) |
| bubbleboybtw | [@bubbleboybtw](https://github.com/bubbleboybtw) |
| WallstreetLeo | [@WallstreetLeo](https://github.com/WallstreetLeo) |
