# CV Follow-Up Agent: Briefing für das Team

## Die Idee in drei Sätzen

Bewerbungssysteme (ATS) lesen Lebensläufe nur nach Stichwörtern. Unser KI-Agent liest die Stellenanzeige und den
Lebenslauf, findet heraus, was unklar ist oder fehlt, und ruft die Person dann kurz an (ca. 5 Minuten), um genau
das nachzufragen. Zum Beispiel: "In Ihrem Lebenslauf gibt es eine Lücke im Jahr 2024, was haben Sie in der Zeit
gemacht?" oder "Sie schreiben Python, in welchem Projekt haben Sie es verwendet?" Am Ende bekommt HR ein Profil
mit den geklärten Fakten und den Originalzitaten der Person.

## Das wichtigste Prinzip

Der Agent bewertet niemanden. Keine Punkte, kein Ranking, keine "Passt zu 80 %", keine Absagen. Er sammelt und
klärt nur Fakten. Alle Entscheidungen trifft ein Mensch im HR-Team. Wir analysieren auch nicht die Stimme, den
Tonfall oder die Nervosität, nur den Inhalt der Antworten. Fragen zu Alter, Familie, Kindern, Religion,
Gesundheit oder Herkunft sind tabu.

## So funktioniert es

1. **Stellenanzeige einlesen:** Anforderungen (Muss / Nice-to-have) und Rahmenbedingungen (Start, Stunden, Sprachen).
2. **Lebenslauf (PDF) einlesen:** Erfahrung, Skills, Sprachen, Lücken in den Daten, vage Angaben.
3. **Gesprächsplan:** Vergleich Anforderungen mit Lebenslauf, daraus 5 bis 6 persönliche Fragen pro Person.
4. **Anruf im Browser:** Der Agent stellt die Fragen. Die Person kann optional den Bildschirm teilen und z. B. ein
   Projekt zeigen. Der Agent speichert die Antworten.
5. **Profil für HR:** Pro Anforderung steht dort: bestätigt, im Gespräch geklärt, weicht vom Lebenslauf ab oder
   nicht besprochen, jeweils mit Zitat. HR klickt dann selbst auf "Einladen" oder "Absagen".

## Unsere Situation (wichtig)

Wir haben **keinen LLM-API-Key** (kein Grok-API, kein anderes Sprachmodell über API). Wir nutzen:

- **Grok Premium mit Grok Build** als "KI-Gehirn beim Bauen": Grok Build liest vor dem Anruf die
  Stellenanzeige und die Lebensläufe und erstellt die Gesprächspläne als Dateien. Nach dem Anruf kann Grok Build
  das HR-Profil zusätzlich verfeinern.
- **Mazed Percept-1** (Hackathon-Key, $50 Guthaben) führt den Anruf live: hört, spricht und sieht den geteilten
  Bildschirm. Läuft nur über **LiveKit** (kostenloses Konto). Im Moment **nur Englisch**.
- **Langfuse** (kostenloses Konto): zeigt in der Demo, was der Agent gemacht hat (jede Aktion im Anruf).
- **Browser-Fallback:** Unsere eigene Anrufseite mit der Sprachfunktion von Chrome funktioniert schon heute
  komplett, auch auf Deutsch, ohne Guthaben. Das ist unser Notfallplan und zeigt den Deutsch-Teil.
- **Nach dem Anruf** wird das HR-Profil sofort per Regeln aus den gespeicherten Antworten gebaut (ohne KI-API).

## Was schon fertig ist

Backend (FastAPI + SQLite), alle Datenformate, Schutzregeln (verbotene Fragen werden automatisch entfernt,
erfundene Zitate werden gelöscht), Anrufseite im Browser, HR-Oberfläche (Streamlit) mit Plänen, Dashboard und
Kandidatenseite, Demo-Daten (eine Stelle bei der fiktiven Firma Praterwerk GmbH in Wien und drei fiktive
Lebensläufe) sowie Tests, die alle grün sind. Ein kompletter Anruf im Browser funktioniert schon heute.

## Eure Aufgaben

Die genauen Aufträge für Grok Build stehen in `GROK_BUILD_PLAN.md` (Karten T1 bis T10). Zuerst den Block "Rules"
aus Abschnitt 3 in Grok Build kopieren, dann die eigene Karte.

**Person 1: "Daten und Profil"**
- T1: Grok Build als "KI beim Bauen" einrichten (Pläne als Dateien erzeugen und automatisch prüfen).
- T2: HR-Profil per Regeln bauen, ohne KI-API.
- Danach: mit Grok Build die Stelle und die drei Lebensläufe vorverarbeiten.
- Später: T5 (Browser-Fallback natürlicher machen), optional T6 (Grok Build verfeinert das Profil).

**Person 2: "Anruf mit Mazed"**
- Kostenloses LiveKit-Cloud-Konto anlegen (cloud.livekit.io), Percept-1 zuerst mit dem Quickstart aus der
  Doku im LiveKit Playground testen.
- T3: neue Werkzeuge für den Agenten (Abweichungen vom Lebenslauf, Startdatum).
- T4: Percept-1 als Gesprächsagent anbinden. Das ist die größte Aufgabe.

**Person 3: "Oberfläche und Demo"**
- T7: HR-Oberfläche anpassen. T8: Langfuse-Konto und Tracing. T9 (optional): Stellenanzeige per URL mit Olostep.
- Demo-Ablauf schreiben, Pitch vorbereiten, Backup-Video eines kompletten Anrufs aufnehmen.

## Zeitplan

| Wann | Ziel |
|---|---|
| in 30 Min. | Code auf allen Laptops, Tests grün, LiveKit- und Langfuse-Konto, Percept-1-Quickstart läuft |
| in 1,5 Std. | T1 und T3 fertig, Stelle und drei Lebensläufe von Grok Build vorverarbeitet |
| in 2,5 Std. | T2 fertig: Profil per Regeln nach einem Browser-Anruf |
| in 3,5 Std. | T4: erster echter Anruf mit Percept-1 |
| in 4,5 Std. | T5, T7 und T8 fertig, komplette Demo einmal durchgespielt |
| 17:15 | Code-Freeze, Demo dreimal üben, Backup-Video |

Wenn wir zu spät dran sind, streichen wir in dieser Reihenfolge: T9, T6, T5, dann den Screenshot in T4. Klappt
Percept-1 bis 16:30 nicht, läuft die Demo über den Browser-Fallback, der schon heute funktioniert.

## Die Demo-Geschichte

1. Wir zeigen die Stelle und die drei Lebensläufe mit den persönlichen Fragen, "vorbereitet von Grok Build".
2. Ein Jurymitglied spielt Sofia Marin (Lücke im Lebenslauf 2024, "4 Jahre Erfahrung" passt nicht zu den Daten).
3. Percept-1 fragt nach der Lücke und der Abweichung, bittet optional, ein Python-Projekt auf dem Bildschirm zu
   zeigen, und beschreibt, was es sieht.
4. Direkt danach sieht HR das Profil mit den Zitaten des Jurymitglieds, dem Screenshot, der Abweichung und dem
   Langfuse-Trace.
5. Optional: kurzer Anruf im Browser-Fallback auf Deutsch, um die Sprachprüfung zu zeigen.

## Los geht's

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # MAZED_API_KEY, LIVEKIT_*, LANGFUSE_* eintragen
python -m seed.seed --reset
uvicorn backend.app.main:app --port 8000
cd frontend && streamlit run Plans.py
python -m pytest -q tests
```

**Regeln:** Keine Schlüssel in den Code, nur in `.env`. Nach jeder Aufgabe die Tests laufen lassen und committen.
Fragen zum Umfang oder zur Demo bitte an die Projektleitung, die sie mit Claude (Koordinator) klärt.
