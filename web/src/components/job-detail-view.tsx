"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { CandidateStatusPill } from "@/components/status-pill";
import { buttonVariants } from "@/components/ui/button";
import type { Candidate, JobPosting } from "@/lib/types";
import { cn } from "@/lib/utils";

type JobDetail = JobPosting & {
  pipelineCount: number;
  pipeline: Candidate[];
};

export function JobDetailView({ id }: { id: string }) {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetch(`/api/jobs/${id}`)
      .then(async (res) => {
        if (!res.ok) throw new Error("Stelle nicht gefunden");
        return (await res.json()) as JobDetail;
      })
      .then((data) => {
        if (!cancelled) setJob(data);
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
            {job.company} · {job.location} · Owner {job.hiringOwner}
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
              Pipeline filtern
            </Link>
          </div>
        </div>

        <section className="grid gap-4 border border-[var(--terminal-line)] bg-[var(--terminal-surface)] p-4 sm:grid-cols-2">
          <div>
            <h2 className="text-sm font-semibold">Muss-Anforderungen</h2>
            <ul className="mt-2 list-inside list-disc text-sm">
              {job.mustHave.map((m) => (
                <li key={m}>{m}</li>
              ))}
            </ul>
          </div>
          <div>
            <h2 className="text-sm font-semibold">Nice-to-have</h2>
            <ul className="mt-2 list-inside list-disc text-sm">
              {job.niceToHave.map((m) => (
                <li key={m}>{m}</li>
              ))}
            </ul>
            <p className="mt-3 text-xs text-[var(--terminal-muted)]">
              Version {job.requirementsVersionId} · Sprachen{" "}
              {job.languages.join(", ")}
            </p>
          </div>
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold">
            Pipeline ({job.pipelineCount})
          </h2>
          {job.pipeline.length === 0 ? (
            <p className="text-sm text-[var(--terminal-muted)]">
              Noch keine Bewerbungen. Über Eingang erfassen.
            </p>
          ) : (
            <ul className="divide-y divide-[var(--terminal-line)] border border-[var(--terminal-line)]">
              {job.pipeline.map((c) => (
                <li key={c.id}>
                  <Link
                    href={`/candidates/${c.id}`}
                    className="flex flex-col gap-1 px-4 py-3 hover:bg-[var(--terminal-surface)] sm:flex-row sm:items-center sm:justify-between"
                  >
                    <span className="font-medium">{c.fullName}</span>
                    <CandidateStatusPill status={c.status} />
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
