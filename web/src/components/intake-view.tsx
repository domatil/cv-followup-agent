"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { Button, buttonVariants } from "@/components/ui/button";
import { fetchCandidate, fetchJobs, postIntake, uploadCv } from "@/lib/backend";
import { upsertCandidate } from "@/lib/store";
import type { JobPosting } from "@/lib/types";
import { cn } from "@/lib/utils";

export function IntakeView() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [jobs, setJobs] = useState<JobPosting[]>([]);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [jobId, setJobId] = useState("");
  const [source, setSource] = useState("Direct apply");
  const [cvFileName, setCvFileName] = useState("");
  const [incomplete, setIncomplete] = useState(false);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [cvFile, setCvFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchJobs()
      .then((data) => {
        setJobs(data);
        const pref = searchParams.get("job");
        setJobId(pref && data.some((j) => j.id === pref) ? pref : data[0]?.id ?? "");
      })
      .catch(() => setError("Stellen konnten nicht geladen werden."));
  }, [searchParams]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const candidate = await postIntake({
        fullName,
        email,
        phone: phone || undefined,
        jobId,
        source,
        cvFileName: cvFileName || undefined,
        incomplete,
      });
      upsertCandidate(candidate);
      router.push(`/candidates/${candidate.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erfassen fehlgeschlagen");
    } finally {
      setBusy(false);
    }
  }

  async function onUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!cvFile || !jobId) return;
    setUploading(true);
    setError(null);
    try {
      const uploaded = await uploadCv(jobId, cvFile);
      const candidate = await fetchCandidate(String(uploaded.id));
      upsertCandidate(candidate);
      router.push(`/candidates/${candidate.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload fehlgeschlagen");
    } finally {
      setUploading(false);
    }
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-xl space-y-6">
        <div className="space-y-2">
          <h1 className="text-[length:var(--type-2xl)] font-semibold tracking-tight">
            Bewerbungseingang
          </h1>
          <p className="text-sm text-[var(--terminal-muted)]">
            Manueller Intake für Demo und Agentur-Weiterleitung. Duplikate werden
            anhand der E-Mail markiert.
          </p>
        </div>

        <form onSubmit={onUpload} className="surface-panel space-y-3 p-4">
          <h2 className="text-lg font-semibold">Lebenslauf (PDF)</h2>
          <p className="text-sm text-[var(--terminal-muted)]">
            PDF zur gewählten Stelle. Neue Fälle zeigen den Vorverarbeitungshinweis
            und können neu geladen werden.
          </p>
          <label className="block space-y-1 text-sm">
            <span>PDF</span>
            <input
              type="file"
              accept="application/pdf,.pdf"
              className="block w-full text-sm"
              onChange={(e) => setCvFile(e.target.files?.[0] ?? null)}
            />
          </label>
          <Button type="submit" disabled={uploading || !cvFile || !jobId}>
            {uploading ? "…" : "CV hochladen"}
          </Button>
        </form>

        <form onSubmit={onSubmit} className="surface-panel space-y-4 p-4">
          <label className="block space-y-1 text-sm">
            <span>Vollständiger Name</span>
            <input
              required
              autoComplete="name"
              className="min-h-11 w-full border border-[var(--line)] bg-[var(--bg)] px-3 text-[var(--terminal-ink)]"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
          </label>
          <label className="block space-y-1 text-sm">
            <span>E-Mail</span>
            <input
              required
              type="email"
              autoComplete="email"
              className="min-h-11 w-full border border-[var(--line)] bg-[var(--bg)] px-3 text-[var(--terminal-ink)]"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label className="block space-y-1 text-sm">
            <span>Telefon (optional)</span>
            <input
              type="tel"
              autoComplete="tel"
              className="min-h-11 w-full border border-[var(--line)] bg-[var(--bg)] px-3 text-[var(--terminal-ink)]"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
            />
          </label>
          <label className="block space-y-1 text-sm">
            <span>Stelle</span>
            <select
              required
              className="min-h-11 w-full border border-[var(--line)] bg-[var(--bg)] px-3 text-[var(--terminal-ink)]"
              value={jobId}
              onChange={(e) => setJobId(e.target.value)}
            >
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.title}
                </option>
              ))}
            </select>
          </label>
          <label className="block space-y-1 text-sm">
            <span>Quelle</span>
            <select
              className="min-h-11 w-full border border-[var(--line)] bg-[var(--bg)] px-3 text-[var(--terminal-ink)]"
              value={source}
              onChange={(e) => setSource(e.target.value)}
            >
              <option>Direct apply</option>
              <option>Referral</option>
              <option>Agency</option>
              <option>LinkedIn</option>
            </select>
          </label>
          <label className="block space-y-1 text-sm">
            <span>CV-Dateiname (Sample)</span>
            <input
              className="min-h-11 w-full border border-[var(--line)] bg-[var(--bg)] px-3 text-[var(--terminal-ink)]"
              placeholder="name.pdf"
              value={cvFileName}
              onChange={(e) => setCvFileName(e.target.value)}
            />
          </label>
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={incomplete}
              onChange={(e) => setIncomplete(e.target.checked)}
            />
            Unvollständig (Dokumente fehlen)
          </label>

          {error ? (
            <p role="alert" className="border border-[var(--line)] bg-[var(--canvas)] px-3 py-2 text-[12px] text-[var(--ink)]">
              {error}
            </p>
          ) : null}

          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={busy || !jobId}>
              {busy ? "…" : "Bewerbung anlegen"}
            </Button>
            <Link
              href="/pipeline"
              className={cn(
                buttonVariants({ variant: "secondary" }),
                "inline-flex min-h-11 items-center",
              )}
            >
              Abbrechen
            </Link>
          </div>
        </form>
      </div>
    </AppShell>
  );
}
