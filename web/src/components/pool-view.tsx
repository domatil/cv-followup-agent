"use client";

import Link from "next/link";
import { useMemo } from "react";
import { AppShell } from "@/components/app-shell";
import { CandidateStatusPill } from "@/components/status-pill";
import { useCandidates } from "@/hooks/use-candidates";
import { formatAtDate } from "@/lib/labels";

export function PoolView() {
  const candidates = useCandidates();
  const pooled = useMemo(
    () => candidates.filter((c) => c.status === "POOLED"),
    [candidates],
  );

  return (
    <AppShell eyebrow={`${pooled.length} im Pool`}>
      <div className="space-y-6">
        <div className="space-y-2">
          <h1 className="text-[length:var(--type-2xl)] font-semibold tracking-tight">
            Talentpool
          </h1>
          <p className="max-w-2xl text-sm text-[var(--terminal-muted)]">
            Pausierte starke Profile ohne aktuelle Einstellung. Reaktivierung
            später über neue Stelle (Sample: Profil öffnen).
          </p>
        </div>

        {pooled.length === 0 ? (
          <p className="border border-[var(--terminal-line)] bg-[var(--terminal-surface)] px-4 py-6 text-sm text-[var(--terminal-muted)]">
            Keine Pool-Einträge. Nach dem Follow-up mit Entscheidung „Talentpool“
            landen Fälle hier.
          </p>
        ) : (
          <ul className="surface-panel divide-y divide-[var(--terminal-line)]">
            {pooled.map((c) => (
              <li key={c.id}>
                <Link
                  href={`/candidates/${c.id}`}
                  className="list-shift flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div>
                    <p className="font-medium">{c.fullName}</p>
                    <p className="text-xs text-[var(--terminal-muted)]">
                      {c.roleTitle} · {c.decisionRecord?.reasonCodes.join(", ") ?? "-"} ·{" "}
                      {formatAtDate(c.updatedAt)}
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <CandidateStatusPill status={c.status} />
                    <span
                      className="list-shift__action text-sm text-[var(--terminal-muted)]"
                      aria-hidden="true"
                    >
                      Öffnen →
                    </span>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </AppShell>
  );
}
