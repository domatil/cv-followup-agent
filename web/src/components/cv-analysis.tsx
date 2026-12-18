import type { Candidate, CvAnalysis } from "@/lib/types";

function period(start?: string | null, end?: string | null) {
  return `${start ?? "?"} bis ${end === "present" ? "heute" : end ?? "?"}`;
}

/** What the CV already says before any call. Facts only, no rating. */
export function CvAnalysisSection({ analysis, source }: { analysis: CvAnalysis; source?: string | null }) {
  const unclear = analysis.gaps.length + analysis.vagueClaims.length + analysis.inconsistencies.length;
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <h2 className="text-lg font-semibold">Lebenslauf-Analyse</h2>
        <p className="text-xs text-[var(--terminal-muted)]">
          vor dem Anruf · {source === "rules" ? "automatisch per Regeln" : source === "ai_api" ? "KI-Agent (API)" : "vorbereitet von Grok Build"} ·{" "}
          {unclear} offene Stelle{unclear === 1 ? "" : "n"} im CV · keine Bewertung
        </p>
      </div>
      <div className="grid gap-4 border border-[var(--terminal-line)] p-4 text-sm md:grid-cols-2">
        <div className="space-y-2">
          <h3 className="text-xs uppercase tracking-wide text-[var(--terminal-muted)]">Erfahrung</h3>
          <ul className="space-y-1.5">
            {analysis.experience.map((e) => (
              <li key={e.id ?? e.company}>
                <span className="font-medium">{e.role}</span>, {e.company}
                <span className="block text-xs text-[var(--terminal-muted)]">
                  {e.id} · {period(e.start, e.end)}
                </span>
              </li>
            ))}
          </ul>
          {analysis.education.length > 0 ? (
            <>
              <h3 className="pt-2 text-xs uppercase tracking-wide text-[var(--terminal-muted)]">Ausbildung</h3>
              <ul className="space-y-1">
                {analysis.education.map((e) => (
                  <li key={e.id ?? e.institution}>
                    {e.degree} {e.field ?? ""}, {e.institution}
                    <span className="block text-xs text-[var(--terminal-muted)]">{period(e.start, e.end)}</span>
                  </li>
                ))}
              </ul>
            </>
          ) : null}
        </div>
        <div className="space-y-2">
          <h3 className="text-xs uppercase tracking-wide text-[var(--terminal-muted)]">Skills und Sprachen</h3>
          <p>
            {analysis.skills.map((s) => (s.context ? `${s.name} (${s.context})` : `${s.name} (ohne Kontext)`)).join(" · ") || "-"}
          </p>
          <p className="text-[var(--terminal-muted)]">
            {analysis.languages.map((l) => `${l.language.toUpperCase()} ${l.level ?? "?"}`).join(" · ") || "-"}
          </p>
          <h3 className="pt-2 text-xs uppercase tracking-wide text-[var(--terminal-muted)]">Im Anruf zu klären</h3>
          <ul className="space-y-1.5">
            {analysis.gaps.map((g) => (
              <li key={g.id}>
                <span className="tabular-nums">{g.id}</span> Lücke {period(g.start, g.end)} ({g.months} Monate)
              </li>
            ))}
            {analysis.inconsistencies.map((i) => (
              <li key={i.id}>
                <span className="tabular-nums">{i.id}</span> {i.description}
              </li>
            ))}
            {analysis.vagueClaims.map((v) => (
              <li key={v.id}>
                <span className="tabular-nums">{v.id}</span> „{v.text}“
                <span className="block text-xs text-[var(--terminal-muted)]">{v.whyUnclear}</span>
              </li>
            ))}
            {unclear === 0 ? <li className="text-[var(--terminal-muted)]">Keine Lücken oder Widersprüche gefunden.</li> : null}
          </ul>
        </div>
      </div>
    </section>
  );
}

/** Stage-aware text instead of an empty "no profile" box. */
export function NoProfileNotice({ candidate }: { candidate: Candidate }) {
  const questions = candidate.planQuestions.length;
  let title = "Profil folgt nach dem Anruf";
  let text = `${questions} Rückfragen sind vorbereitet. Nach dem Anruf erscheinen hier die geklärten Fakten mit Zitaten.`;
  if (candidate.status === "INCOMPLETE") {
    title = "Lebenslauf fehlt";
    text = "Die Bewerbung ist ohne Lebenslauf eingegangen. Der Analyse-Agent hat eine E-Mail zur Nachreichung vorbereitet (Reiter Kommunikation). Sobald der Lebenslauf da ist, werden Analyse und Rückfragen automatisch erstellt.";
  } else if (candidate.status === "NEW" || questions === 0) {
    title = "Lebenslauf eingegangen, Analyse ausstehend";
    text = candidate.preprocessingHint
      ? `Der Lebenslauf hat keinen lesbaren Text (Scan). Grok Build muss ihn vorbereiten: ${candidate.preprocessingHint}`
      : "Der Analyse-Agent erstellt Analyse und Rückfragen automatisch. Falls nicht: „Wartende analysieren“ in Bewerbungen.";
  } else if (candidate.status === "CALL_READY") {
    title = "Anruf-Link verschickt";
    text = `${questions} Rückfragen sind vorbereitet. Sobald die Person den Link öffnet und das Gespräch beendet, erscheint hier das Faktenprofil.`;
  }
  return (
    <section className="border border-dashed border-[var(--terminal-line)] px-4 py-6">
      <h2 className="text-lg font-semibold">{title}</h2>
      <p className="mt-1 text-sm text-[var(--terminal-muted)]">{text}</p>
    </section>
  );
}
