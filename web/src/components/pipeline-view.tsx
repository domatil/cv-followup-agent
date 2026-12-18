"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { AppShell } from "@/components/app-shell";
import { CallInvitationNotice } from "@/components/call-invitation";
import { CandidateStatusPill } from "@/components/status-pill";
import { useDetailPanel } from "@/components/swiss/detail-panel-context";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useCandidates } from "@/hooks/use-candidates";
import { analyzePending, createCallSession, fetchCandidates } from "@/lib/backend";
import { formatAtDate, statusLabel, timeInStageDays } from "@/lib/labels";
import { setCandidates, upsertCandidate } from "@/lib/store";
import type { CallSession, Candidate, CandidateStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

type FilterId =
  | "all"
  | "ready"
  | "needs_call"
  | "in_call"
  | "new"
  | "interview"
  | "offer"
  | "decided"
  | CandidateStatus;

const FILTERS: { id: FilterId; label: string }[] = [
  { id: "all", label: "Alle" },
  { id: "new", label: "Eingang" },
  { id: "ready", label: "Bereit zur Entscheidung" },
  { id: "needs_call", label: "Anruf offen" },
  { id: "in_call", label: "Im Anruf" },
  { id: "interview", label: "Interview" },
  { id: "offer", label: "Angebot" },
  { id: "decided", label: "Vorentscheid" },
  { id: "INVITED", label: "Eingeladen" },
  { id: "REJECTED", label: "Abgesagt" },
  { id: "POOLED", label: "Talentpool" },
  { id: "HIRED", label: "Eingestellt" },
];

/** Stage order for sorting by status: from intake to the end of the process. */
const STAGE_ORDER: CandidateStatus[] = [
  "NEW", "INCOMPLETE", "ON_HOLD", "PLANNED", "CALL_READY", "IN_CALL", "PROFILE_READY",
  "INVITED", "INTERVIEW_SCHEDULED", "INTERVIEW_DONE", "OFFER_DRAFT", "OFFER_SENT",
  "OFFER_ACCEPTED", "HIRED", "POOLED", "OFFER_DECLINED", "REJECTED", "WITHDRAWN",
];

type SortKey = "name" | "status" | "role" | "source" | "blockers" | "updated";

function compareBy(key: SortKey, a: Candidate, b: Candidate): number {
  switch (key) {
    case "name":
      return a.fullName.localeCompare(b.fullName, "de");
    case "status":
      return STAGE_ORDER.indexOf(a.status) - STAGE_ORDER.indexOf(b.status);
    case "role":
      return a.roleTitle.localeCompare(b.roleTitle, "de");
    case "source":
      return a.source.localeCompare(b.source, "de");
    case "blockers":
      return blockerCount(a) - blockerCount(b);
    case "updated":
      return a.updatedAt.localeCompare(b.updatedAt);
  }
}

function matchesFilter(c: Candidate, filter: FilterId): boolean {
  if (filter === "all") return true;
  if (filter === "ready") return c.status === "PROFILE_READY";
  if (filter === "needs_call")
    return c.status === "PLANNED" || c.status === "CALL_READY";
  if (filter === "in_call") return c.status === "IN_CALL";
  if (filter === "new")
    return c.status === "NEW" || c.status === "INCOMPLETE" || c.status === "ON_HOLD";
  if (filter === "interview")
    return (
      c.status === "INVITED" ||
      c.status === "INTERVIEW_SCHEDULED" ||
      c.status === "INTERVIEW_DONE"
    );
  if (filter === "offer")
    return (
      c.status === "OFFER_DRAFT" ||
      c.status === "OFFER_SENT" ||
      c.status === "OFFER_ACCEPTED" ||
      c.status === "OFFER_DECLINED"
    );
  if (filter === "decided")
    return (
      c.status === "INVITED" ||
      c.status === "REJECTED" ||
      c.status === "POOLED"
    );
  return c.status === filter;
}

function blockerCount(c: Candidate): number {
  const open = c.profile?.openPoints.length ?? 0;
  const must = (c.profile?.requirements ?? []).filter(
    (r) => r.kind === "must" && r.status === "not_discussed",
  ).length;
  const diffs = c.profile?.differencesFromCv.length ?? 0;
  return open + must + (diffs > 0 ? diffs : 0);
}

export function PipelineView() {
  const candidates = useCandidates();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const filter = (searchParams.get("filter") as FilterId) || "all";
  const jobFilter = searchParams.get("job");
  const query = (searchParams.get("q") ?? "").trim().toLowerCase();
  const sinceDays = searchParams.get("since");
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "updated", dir: -1 });

  function toggleSort(key: SortKey) {
    setSort((prev) =>
      prev.key === key ? { key, dir: prev.dir === 1 ? -1 : 1 } : { key, dir: key === "updated" ? -1 : 1 },
    );
  }

  function sortMark(key: SortKey) {
    if (sort.key !== key) return <span className="text-[var(--ink-3)]"> ↕</span>;
    return <span> {sort.dir === 1 ? "↑" : "↓"}</span>;
  }
  const [message, setMessage] = useState<string | null>(null);
  const [invite, setInvite] = useState<{ name: string; invitation: NonNullable<CallSession["invitation"]> } | null>(null);
  const { panel, setPanel } = useDetailPanel();
  const selectedHref = panel?.href ?? null;

  function selectCandidate(c: Candidate) {
    setPanel({
      title: c.fullName,
      kpiLabel: "Status",
      kpi: statusLabel(c.status),
      rows: [
        { label: "Stelle", value: c.roleTitle },
        { label: "Quelle", value: c.source },
        { label: "Blocker", value: String(blockerCount(c)) },
        {
          label: "Start",
          value: c.profile?.logistics?.earliestStartDate ?? c.startDate ?? "-",
        },
        { label: "Aktualisiert", value: formatAtDate(c.updatedAt) },
        { label: "E-Mail", value: c.email },
      ],
      href: `/candidates/${c.id}`,
    });
  }
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [startUntil, setStartUntil] = useState("");
  const [germanOnly, setGermanOnly] = useState(false);
  const [differsOnly, setDiffersOnly] = useState(false);

  const rows = useMemo(() => {
    let sinceIso: string | null = null;
    if (sinceDays !== null && sinceDays !== "") {
      const from = new Date();
      from.setHours(0, 0, 0, 0);
      from.setDate(from.getDate() - Number(sinceDays));
      sinceIso = from.toISOString();
    }
    return candidates
      .filter((c) => {
        if (!matchesFilter(c, filter) || (jobFilter && c.jobId !== jobFilter)) {
          return false;
        }
        if (query) {
          const hay = `${c.fullName} ${c.email} ${c.roleTitle} ${c.source}`.toLowerCase();
          if (!hay.includes(query)) return false;
        }
        if (sinceIso && new Date(c.appliedAt).toISOString() < sinceIso) return false;
        if (startUntil) {
          const start = c.profile?.logistics?.earliestStartDate;
          if (!start || start > startUntil) return false;
        }
        if (germanOnly && !c.germanSegmentInCall) return false;
        if (differsOnly && !c.differsFromCv && !(c.profile?.differencesFromCv.length)) {
          return false;
        }
        return true;
      })
      .sort((a, b) => compareBy(sort.key, a, b) * sort.dir || a.fullName.localeCompare(b.fullName, "de"));
  }, [candidates, filter, jobFilter, query, sinceDays, startUntil, germanOnly, differsOnly, sort]);

  const readyCount = candidates.filter((c) => c.status === "PROFILE_READY").length;
  const waiting = candidates.filter((c) => c.status === "NEW").length;

  function setFilter(next: FilterId) {
    const params = new URLSearchParams(searchParams.toString());
    if (next === "all") params.delete("filter");
    else params.set("filter", next);
    router.replace(`${pathname}?${params.toString()}`);
  }

  async function onCreateCall(candidate: Candidate) {
    setBusyId(candidate.id);
    setMessage(null);
    setInvite(null);
    setError(null);
    try {
      const session = await createCallSession(candidate.id);
      setMessage(`${candidate.fullName}: ${session.message}`);
      setInvite(session.invitation ? { name: candidate.fullName, invitation: session.invitation } : null);
      upsertCandidate({
        ...candidate,
        status: "CALL_READY",
        activeCallId: session.callId,
        callUrl: session.candidateCallUrl,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Anruf fehlgeschlagen");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <AppShell wide eyebrow={`${process.env.NEXT_PUBLIC_API_BASE ? "Live" : "Sample"} · ${readyCount} bereit`}>
      <div className="space-y-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div className="space-y-1.5">
            <h1 className="type-page">Bewerbungen</h1>
            <p className="type-micro max-w-2xl">
              {readyCount} bereit · {candidates.length} gesamt ·{" "}
              {rows.length} Treffer
              {jobFilter ? ` · Job gefiltert` : ""} · keine Scores
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {waiting > 0 ? (
              <Button
                variant="secondary"
                disabled={busyId === "agent"}
                onClick={async () => {
                  setBusyId("agent");
                  setError(null);
                  try {
                    const done = await analyzePending();
                    setCandidates(await fetchCandidates());
                    setMessage(
                      `Analyse-Agent: ${done.analysed.length} analysiert, ${done.documentsRequested.length} Unterlagen-Anfragen vorbereitet` +
                        (done.failed.length ? `, ${done.failed.length} brauchen Grok Build (PDF ohne Text)` : ""),
                    );
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "Analyse fehlgeschlagen");
                  } finally {
                    setBusyId(null);
                  }
                }}
              >
                {busyId === "agent" ? "…" : `Wartende analysieren (${waiting})`}
              </Button>
            ) : null}
            <Link
              href="/intake"
              className={cn(buttonVariants(), "inline-flex min-h-11 items-center")}
            >
              Bewerbung erfassen
            </Link>
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setFilter(f.id)}
              className={`min-h-7 border px-3 text-[12px] transition-colors duration-150 ${
                filter === f.id
                  ? "border-[var(--blue)] bg-[var(--blue)] text-[var(--blue-ink)]"
                  : "border-[var(--line)] bg-[var(--bg)] text-[var(--ink-2)] hover:text-[var(--ink)]"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-end gap-3 border border-[var(--terminal-line)] px-3 py-3 text-sm">
          <label className="space-y-1">
            <span className="block text-xs text-[var(--terminal-muted)]">Start bis</span>
            <input
              type="date"
              value={startUntil}
              onChange={(e) => setStartUntil(e.target.value)}
              className="min-h-11 border border-[var(--line)] bg-[var(--bg)] px-2 text-[var(--terminal-ink)]"
            />
          </label>
          <label className="flex min-h-11 items-center gap-2">
            <input
              type="checkbox"
              checked={germanOnly}
              onChange={(e) => setGermanOnly(e.target.checked)}
            />
            Teil des Anrufs auf Deutsch
          </label>
          <label className="flex min-h-11 items-center gap-2">
            <input
              type="checkbox"
              checked={differsOnly}
              onChange={(e) => setDiffersOnly(e.target.checked)}
            />
            Weicht vom CV ab
          </label>
        </div>

        {message ? (
          <p role="status" className="border border-[var(--terminal-line)] px-3 py-2 text-sm">
            {message}
          </p>
        ) : null}
        {invite ? <CallInvitationNotice name={invite.name} invitation={invite.invitation} /> : null}
        {error ? (
          <p role="alert" className="border border-[var(--line)] bg-[var(--canvas)] px-3 py-2 text-[12px] text-[var(--ink)]">
            {error}
          </p>
        ) : null}

        {rows.length === 0 ? (
          <div className="border border-dashed border-[var(--terminal-line)] px-4 py-10 text-center">
            <p className="text-sm font-medium">Keine Treffer in diesem Filter</p>
            <button
              type="button"
              className="mt-3 text-sm underline"
              onClick={() => setFilter("all")}
            >
              Filter zurücksetzen
            </button>
          </div>
        ) : (
          <div className="surface-panel">
            <Table className="table-fixed">
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className="w-[26%] text-[var(--terminal-muted)]">
                    <button type="button" className="cursor-pointer hover:text-[var(--ink)]" onClick={() => toggleSort("name")} aria-label="Nach Name sortieren">
                      Name
                      {sortMark("name")}
                    </button>
                  </TableHead>
                  <TableHead className="w-[118px] text-[var(--terminal-muted)]">
                    <button type="button" className="cursor-pointer hover:text-[var(--ink)]" onClick={() => toggleSort("status")} aria-label="Nach Status sortieren">
                      Status
                      {sortMark("status")}
                    </button>
                  </TableHead>
                  <TableHead className="hidden w-[22%] text-[var(--terminal-muted)] md:table-cell">
                    <button type="button" className="cursor-pointer hover:text-[var(--ink)]" onClick={() => toggleSort("role")} aria-label="Nach Stelle sortieren">
                      Stelle
                      {sortMark("role")}
                    </button>
                  </TableHead>
                  <TableHead className="hidden w-[11%] text-[var(--terminal-muted)] md:table-cell">
                    <button type="button" className="cursor-pointer hover:text-[var(--ink)]" onClick={() => toggleSort("source")} aria-label="Nach Quelle sortieren">
                      Quelle
                      {sortMark("source")}
                    </button>
                  </TableHead>
                  <TableHead className="hidden w-[64px] text-right text-[var(--terminal-muted)] lg:table-cell">
                    <button type="button" className="cursor-pointer hover:text-[var(--ink)]" onClick={() => toggleSort("blockers")} aria-label="Nach Blocker sortieren">
                      Blocker
                      {sortMark("blockers")}
                    </button>
                  </TableHead>
                  <TableHead className="hidden w-[96px] text-right text-[var(--terminal-muted)] lg:table-cell">
                    <button type="button" className="cursor-pointer hover:text-[var(--ink)]" onClick={() => toggleSort("updated")} aria-label="Nach In Stage sortieren">
                      In Stage
                      {sortMark("updated")}
                    </button>
                  </TableHead>
                  <TableHead className="w-[176px] text-right text-[var(--terminal-muted)]">
                    Aktionen
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((c) => (
                  <TableRow
                    key={c.id}
                    tabIndex={0}
                    aria-selected={selectedHref === `/candidates/${c.id}`}
                    className={cn(
                      "cursor-pointer",
                      selectedHref === `/candidates/${c.id}` && "bg-[var(--canvas)]",
                    )}
                    onClick={(e) => {
                      if ((e.target as HTMLElement).closest("a,button")) return;
                      selectCandidate(c);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        selectCandidate(c);
                      }
                    }}
                  >
                    <TableCell className="align-top">
                      <Link
                        href={`/candidates/${c.id}`}
                        title={c.fullName}
                        className="block truncate font-medium underline-offset-4 hover:underline"
                      >
                        {c.fullName}
                      </Link>
                      <p className="mt-0.5 truncate text-xs text-[var(--terminal-muted)]" title={c.email}>
                        {c.email}
                      </p>
                    </TableCell>
                    <TableCell className="align-top">
                      <CandidateStatusPill status={c.status} />
                    </TableCell>
                    <TableCell className="hidden truncate align-top text-sm text-[var(--terminal-muted)] md:table-cell" title={c.roleTitle}>
                      {c.roleTitle}
                    </TableCell>
                    <TableCell className="hidden truncate align-top text-sm text-[var(--terminal-muted)] md:table-cell" title={c.source}>
                      {c.source}
                    </TableCell>
                    <TableCell className="hidden align-top text-right text-sm tabular lg:table-cell">
                      {blockerCount(c)}
                    </TableCell>
                    <TableCell className="hidden align-top text-right text-sm tabular text-[var(--terminal-muted)] lg:table-cell">
                      {timeInStageDays(c.updatedAt)}
                      <span className="mt-1 block text-xs">
                        {formatAtDate(c.updatedAt)}
                      </span>
                    </TableCell>
                    <TableCell className="align-top">
                      <div className="flex flex-nowrap items-center justify-end gap-2">
                        <Link
                          href={`/candidates/${c.id}`}
                          className={cn(
                            buttonVariants({ variant: "outline", size: "sm" }),
                            "inline-flex min-h-11 items-center sm:min-h-7",
                          )}
                        >
                          Öffnen
                        </Link>
                        {c.status === "PLANNED" || c.status === "CALL_READY" ? (
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={busyId === c.id || Boolean(c.callBlocker)}
                            title={c.callBlocker ?? undefined}
                            onClick={() => onCreateCall(c)}
                          >
                            {busyId === c.id ? "…" : "Anruf-Link"}
                          </Button>
                        ) : null}
                        {c.status === "IN_CALL" ? (
                          <span className="text-xs text-[var(--terminal-muted)]">
                            Läuft…
                          </span>
                        ) : null}
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </div>
    </AppShell>
  );
}
