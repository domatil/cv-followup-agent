"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { buttonVariants } from "@/components/ui/button";
import { fetchJobs } from "@/lib/backend";
import { formatAtDate } from "@/lib/labels";
import type { JobPosting } from "@/lib/types";
import { cn } from "@/lib/utils";

export function JobsView() {
  const [jobs, setJobs] = useState<JobPosting[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchJobs()
      .then((data) => {
        if (!cancelled) setJobs(data);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Stellen laden fehlgeschlagen");
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="space-y-2">
          <h1 className="text-[length:var(--type-2xl)] font-semibold tracking-tight">
            Stellen
          </h1>
          <p className="max-w-2xl text-sm text-[var(--terminal-muted)]">
            Offene und geschlossene Anforderungen. Jede Stelle trägt eine
            Requirements-Version für den Follow-up-Plan.
          </p>
          <Link
            href="/intake"
            className={cn(buttonVariants(), "inline-flex min-h-11 items-center")}
          >
            Bewerbung zu Stelle erfassen
          </Link>
        </div>

        {error ? (
          <p role="alert" className="border border-[var(--line)] bg-[var(--canvas)] px-3 py-2 text-[12px] text-[var(--ink)]">
            {error}
          </p>
        ) : null}

        {jobs.length === 0 && !error ? (
          <p className="text-sm text-[var(--terminal-muted)]">Stellen werden geladen …</p>
        ) : (
          <ul className="space-y-3">
            {jobs.map((job) => (
              <li
                key={job.id}
                className="surface-panel p-4"
              >
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="space-y-1">
                    <Link
                      href={`/jobs/${job.id}`}
                      className="text-lg font-semibold underline-offset-4 hover:underline"
                    >
                      {job.title}
                    </Link>
                    <p className="text-sm text-[var(--terminal-muted)]">
                      {job.company} · {job.location} · {job.hoursPerWeek} h/W ·{" "}
                      {job.startWindow}
                    </p>
                    <p className="text-xs text-[var(--terminal-muted)]">
                      Status {job.status} · Headcount {job.headcount} · req{" "}
                      {job.requirementsVersionId} · angelegt{" "}
                      {formatAtDate(job.createdAt)}
                    </p>
                  </div>
                  <Link
                    href={`/pipeline?job=${job.id}`}
                    className={cn(
                      buttonVariants({ variant: "secondary" }),
                      "inline-flex min-h-11 items-center",
                    )}
                  >
                    Pipeline
                  </Link>
                </div>
                <div className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
                  <div>
                    <p className="text-xs text-[var(--terminal-muted)]">Muss</p>
                    <ul className="list-inside list-disc">
                      {job.mustHave.map((m) => (
                        <li key={m}>{m}</li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <p className="text-xs text-[var(--terminal-muted)]">Nice-to-have</p>
                    <ul className="list-inside list-disc">
                      {job.niceToHave.map((m) => (
                        <li key={m}>{m}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </AppShell>
  );
}
