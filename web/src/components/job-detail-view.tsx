"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { CandidateStatusPill } from "@/components/status-pill";
import { buttonVariants } from "@/components/ui/button";
import { fetchCandidates, fetchJob } from "@/lib/backend";
import { safeHttpUrl } from "@/lib/safe-url";
import type { Candidate, JobPosting } from "@/lib/types";
import { cn } from "@/lib/utils";

export function JobDetailView({ id }: { id: string }) {
  const [job, setJob] = useState<JobPosting | null>(null);
  const [pipeline, setPipeline] = useState<Candidate[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([fetchJob(id), fetchCandidates()])
      .then(([posting, candidates]) => {
        if (cancelled) return;
        setJob(posting);
        setPipeline(candidates.filter((candidate) => candidate.jobId === posting.id));
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Laden fehlgeschlagen");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [id]);

  if (error) {
    return (
      <AppShell>
        <div className="space-y-4">
          <h1 className="text-2xl font-semibold">Stelle nicht gefunden</h1>
          <Link href="/jobs" className={cn(buttonVariants(), "inline-flex")}>
            Zu Stellen
          </Link>
        </div>
      </AppShell>
    );
  }

  if (!job) {
    return (
      <AppShell>
        <p className="text-sm text-[var(--terminal-muted)]">Stelle wird geladen …</p>
      </AppShell>
    );
  }

  const trace = safeHttpUrl(job.langfuseUrl ?? undefined);

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="space-y-2">
          <Link href="/jobs" className="text-sm underline-offset-4 hover:underline">
            ← Stellen
          </Link>
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">
            {job.title}
          </h1>
          <p className="text-sm text-[var(--terminal-muted)]">
            {job.company} · {job.location || "-"} · Owner {job.hiringOwner}
          </p>
          <div className="flex flex-wrap gap-2">
            <Link
              href={`/intake?job=${job.id}`}
              className={cn(buttonVariants(), "inline-flex min-h-11 items-center")}
            >
              Bewerbung erfassen
            </Link>
            <Link
              href={`/pipeline?job=${job.id}`}
              className={cn(
                buttonVariants({ variant: "secondary" }),
                "inline-flex min-h-11 items-center",
              )}
            >
              Bewerbungen filtern
            </Link>
          </div>
        </div>

        <section className="grid gap-4 border border-[var(--terminal-line)] bg-[var(--terminal-surface)] p-4 sm:grid-cols-2">
          <div>
            <h2 className="text-sm font-semibold">Muss-Anforderungen</h2>
            <ul className="mt-2 list-inside list-disc text-sm">
              {job.mustHave.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
          <div>
            <h2 className="text-sm font-semibold">Nice-to-have</h2>
            <ul className="mt-2 list-inside list-disc text-sm">
              {job.niceToHave.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        </section>

        <section className="border border-[var(--terminal-line)] bg-[var(--terminal-surface)] p-4 text-sm">
          <h2 className="text-sm font-semibold">Logistik</h2>
          <dl className="mt-2 grid gap-2 sm:grid-cols-2">
            <div>
              <dt className="text-xs text-[var(--terminal-muted)]">Ort</dt>
              <dd>{job.location || "-"}</dd>
            </div>
            <div>
              <dt className="text-xs text-[var(--terminal-muted)]">Stunden</dt>
              <dd className="tabular-nums">{job.hoursPerWeek} h/W</dd>
            </div>
            <div>
              <dt className="text-xs text-[var(--terminal-muted)]">Start</dt>
              <dd>{job.startWindow || "-"}</dd>
            </div>
            <div>
              <dt className="text-xs text-[var(--terminal-muted)]">Sprachen</dt>
              <dd>{job.languages.length ? job.languages.join(", ") : "-"}</dd>
            </div>
          </dl>
          <p className="mt-3 text-xs text-[var(--terminal-muted)]">
            Version {job.requirementsVersionId}
          </p>
          {trace ? (
            <a className="mt-2 inline-block text-sm underline" href={trace} target="_blank" rel="noopener noreferrer">
              Langfuse Trace
            </a>
          ) : null}
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Bewerbungen ({pipeline.length})</h2>
          {pipeline.length === 0 ? (
            <p className="text-sm text-[var(--terminal-muted)]">
              Noch keine Bewerbungen. Über Eingang erfassen.
            </p>
          ) : (
            <ul className="divide-y divide-[var(--terminal-line)] border border-[var(--terminal-line)]">
              {pipeline.map((candidate) => (
                <li key={candidate.id}>
                  <Link
                    href={`/candidates/${candidate.id}`}
                    className="flex flex-col gap-1 px-4 py-3 hover:bg-[var(--terminal-surface)] sm:flex-row sm:items-center sm:justify-between"
                  >
                    <span className="font-medium">{candidate.fullName}</span>
                    <CandidateStatusPill status={candidate.status} />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </AppShell>
  );
}
