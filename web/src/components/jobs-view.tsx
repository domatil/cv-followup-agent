"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { Button, buttonVariants } from "@/components/ui/button";
import { fetchJobs, parseJob } from "@/lib/backend";
import { formatAtDate } from "@/lib/labels";
import type { JobPosting } from "@/lib/types";
import { cn } from "@/lib/utils";

export function JobsView() {
  const [jobs, setJobs] = useState<JobPosting[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [parsedId, setParsedId] = useState<string | null>(null);

  function loadJobs() {
    return fetchJobs().then((data) => {
      setJobs(data);
      return data;
    });
  }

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

  async function onParse(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const before = new Set(jobs.map((job) => job.id));
      await parseJob(url.trim() ? { url: url.trim() } : { text });
      const data = await loadJobs();
      const created = data.find((job) => !before.has(job.id)) ?? data[0];
      setParsedId(created?.id ?? null);
      setText("");
      setUrl("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Parse fehlgeschlagen");
    } finally {
      setBusy(false);
    }
  }

  const parsed = jobs.find((job) => job.id === parsedId) ?? null;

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

        <form onSubmit={onParse} className="surface-panel space-y-3 p-4">
          <h2 className="text-lg font-semibold">Stelle einlesen</h2>
          <label className="block space-y-1 text-sm">
            <span>Text einfügen</span>
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={6}
              className="w-full border border-[var(--line)] bg-[var(--bg)] px-3 py-2 text-[var(--terminal-ink)]"
              placeholder="Stellenanzeige"
            />
          </label>
          <label className="block space-y-1 text-sm">
            <span>oder URL</span>
            <input
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              className="min-h-11 w-full border border-[var(--line)] bg-[var(--bg)] px-3 text-[var(--terminal-ink)]"
              placeholder="https://"
            />
          </label>
          <Button type="submit" disabled={busy || (!text.trim() && !url.trim())}>
            {busy ? "…" : "Parse"}
          </Button>
        </form>

        {parsed ? (
          <section className="surface-panel space-y-3 p-4">
            <h2 className="text-lg font-semibold">{parsed.title}</h2>
            <p className="text-sm text-[var(--terminal-muted)]">
              {parsed.company} · {parsed.location || "-"} · {parsed.hoursPerWeek} h/W ·{" "}
              Start {parsed.startWindow || "-"} ·{" "}
              {parsed.languages.length ? parsed.languages.join(", ") : "keine Sprache angegeben"}
            </p>
            <div className="grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <p className="text-xs text-[var(--terminal-muted)]">Muss</p>
                <ul className="list-inside list-disc">
                  {parsed.mustHave.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="text-xs text-[var(--terminal-muted)]">Nice-to-have</p>
                <ul className="list-inside list-disc">
                  {parsed.niceToHave.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            </div>
          </section>
        ) : null}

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
                    Bewerbungen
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
