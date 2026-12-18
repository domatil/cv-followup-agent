"use client";

import { CallInvitationNotice } from "@/components/call-invitation";
import { CvAnalysisSection, NoProfileNotice } from "@/components/cv-analysis";
import Link from "next/link";
import { FileText, Phone } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AppShell } from "@/components/app-shell";
import {
  CandidateStatusPill,
  RequirementStatusPill,
} from "@/components/status-pill";
import { Button, buttonVariants } from "@/components/ui/button";
import { useCandidate } from "@/hooks/use-candidates";
import {
  acknowledgeOpenPoints,
  completeIncomplete,
  completeInterview,
  createCallSession,
  fetchCandidate,
  fetchEvents,
  fetchInterviews,
  fetchMessages,
  fetchNeighbors,
  fetchNotes,
  fetchOffer,
  getCall,
  holdCandidate,
  postDecision,
  postNote,
  reloadCandidate,
  scheduleInterview,
  sendMessage,
  updateOffer,
} from "@/lib/backend";
import {
  callStatusLabel,
  coverageLabel,
  eventTypeLabel,
  formatAtDate,
  kindLabel,
  questionSourceLabel,
} from "@/lib/labels";
import { upsertCandidate } from "@/lib/store";
import type {
  ActivityEvent,
  CallSession,
  Candidate,
  CommMessage,
  InternalNote,
  InterviewRound,
  OfferPackage,
} from "@/lib/types";
import {
  COMM_TEMPLATES,
  INVITE_REASON_CODES,
  POOL_REASON_CODES,
  REJECT_REASON_CODES,
} from "@/lib/types";
import { safeHttpUrl } from "@/lib/safe-url";
import { cn } from "@/lib/utils";

type TabId = "overview" | "comms" | "interview" | "offer" | "audit";

export function CandidateDetail({ id }: { id: string }) {
  const candidate = useCandidate(id);
  const [tab, setTab] = useState<TabId>("overview");
  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [call, setCall] = useState<CallSession | null>(null);
  const [events, setEvents] = useState<ActivityEvent[]>([]);
  const [notes, setNotes] = useState<InternalNote[]>([]);
  const [messages, setMessages] = useState<CommMessage[]>([]);
  const [interviews, setInterviews] = useState<InterviewRound[]>([]);
  const [offer, setOffer] = useState<OfferPackage | null>(null);
  const [noteDraft, setNoteDraft] = useState("");
  const [neighbors, setNeighbors] = useState<{
    prevId: string | null;
    nextId: string | null;
  }>({ prevId: null, nextId: null });
  const [decisionNote, setDecisionNote] = useState("");
  const [reasonCodes, setReasonCodes] = useState<string[]>([]);
  const [overrideOpen, setOverrideOpen] = useState(false);
  const [overrideReason, setOverrideReason] = useState("");
  const [openAckLocal, setOpenAck] = useState(false);
  const openAck = openAckLocal || Boolean(candidate?.openPointsAckAt);
  const [confirmDecision, setConfirmDecision] = useState<
    "invite" | "reject" | "pool" | null
  >(null);
  const [interviewAt, setInterviewAt] = useState("2026-12-22T10:00");
  const [interviewLocation, setInterviewLocation] = useState("Wien / Video");
  const [interviewNotes, setInterviewNotes] = useState("");

  const refreshSide = useCallback(async (candidateId: string) => {
    const [ev, nt, nb, msg, ints, off] = await Promise.all([
      fetchEvents(candidateId),
      fetchNotes(candidateId),
      fetchNeighbors(candidateId),
      fetchMessages(candidateId),
      fetchInterviews(candidateId),
      fetchOffer(candidateId),
    ]);
    setEvents(ev);
    setNotes(nt);
    setNeighbors(nb);
    setMessages(msg);
    setInterviews(ints);
    setOffer(off);
  }, []);

  useEffect(() => {
    const candidateId = candidate?.id;
    if (!candidateId) return;
    const timer = window.setTimeout(() => {
      void refreshSide(candidateId);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [candidate?.id, candidate?.updatedAt, refreshSide]);

  useEffect(() => {
    if (!candidate?.activeCallId) return;
    if (candidate.status !== "CALL_READY" && candidate.status !== "IN_CALL") {
      return;
    }
    let cancelled = false;
    const tick = async () => {
      try {
        const session = await getCall(candidate.activeCallId!);
        if (cancelled) return;
        setCall(session);
        if (
          session.status === "completed" ||
          session.status === "failed" ||
          session.status === "no_consent" ||
          session.status === "abandoned"
        ) {
          const fresh = await fetchCandidate(candidate.id);
          upsertCandidate(fresh);
          await refreshSide(candidate.id);
        } else if (
          session.status === "in_progress" ||
          session.status === "processing"
        ) {
          const fresh = await fetchCandidate(candidate.id);
          upsertCandidate(fresh);
        }
      } catch {
        // ignore poll errors
      }
    };
    void tick();
    const idTimer = window.setInterval(() => void tick(), 2000);
    return () => {
      cancelled = true;
      window.clearInterval(idTimer);
    };
  }, [candidate?.activeCallId, candidate?.status, candidate?.id, refreshSide]);

  const blockers = useMemo(() => {
    if (!candidate?.profile) {
      return { openPoints: [] as string[], mustUndiscussed: [] as string[] };
    }
    return {
      openPoints: candidate.profile.openPoints,
      mustUndiscussed: candidate.profile.requirements
        .filter((r) => r.kind === "must" && r.status === "not_discussed")
        .map((r) => r.label),
    };
  }, [candidate]);

  const decideBlocked =
    Boolean(candidate) &&
    candidate!.status === "PROFILE_READY" &&
    (blockers.openPoints.length > 0 || blockers.mustUndiscussed.length > 0) &&
    !overrideOpen &&
    !openAck;

  if (!candidate) {
    return (
      <AppShell>
        <div className="space-y-4">
          <h1 className="text-2xl font-semibold">Kandidat nicht gefunden</h1>
          <Link href="/pipeline" className={cn(buttonVariants(), "inline-flex")}>
            Zu den Bewerbungen
          </Link>
        </div>
      </AppShell>
    );
  }

  async function onReload(c: Candidate) {
    setBusy("reload");
    setError(null);
    try {
      const next = await reloadCandidate(c.id);
      upsertCandidate(next);
      setBanner("Neu geladen. Status ist geplant, der Gesprächsplan ist da.");
      await refreshSide(c.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reload fehlgeschlagen");
    } finally {
      setBusy(null);
    }
  }

  async function onComplete(c: Candidate) {
    setBusy("complete");
    try {
      const next = await completeIncomplete(c.id);
      upsertCandidate(next);
      setBanner("Dokumente als vollständig markiert → Neu.");
      await refreshSide(c.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Aktualisieren fehlgeschlagen");
    } finally {
      setBusy(null);
    }
  }

  async function onHold(c: Candidate) {
    setBusy("hold");
    try {
      const next = await holdCandidate(c.id);
      upsertCandidate(next);
      setBanner("Fall pausiert (On Hold).");
      await refreshSide(c.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Pausieren fehlgeschlagen");
    } finally {
      setBusy(null);
    }
  }

  async function onCall(c: Candidate) {
    setBusy("call");
    setError(null);
    try {
      const session = await createCallSession(c.id);
      setCall(session);
      const fresh = await fetchCandidate(c.id);
      upsertCandidate(fresh);
      setBanner(session.message);
      await refreshSide(c.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Anruf fehlgeschlagen");
    } finally {
      setBusy(null);
    }
  }

  async function onAck(c: Candidate) {
    setBusy("ack");
    try {
      await acknowledgeOpenPoints(c.id);
      setOpenAck(true);
      setBanner("Offene Punkte als gelesen bestätigt.");
      await refreshSide(c.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ack fehlgeschlagen");
    } finally {
      setBusy(null);
    }
  }

  async function onAddNote(c: Candidate) {
    if (!noteDraft.trim()) return;
    setBusy("note");
    try {
      await postNote(c.id, noteDraft.trim());
      setNoteDraft("");
      await refreshSide(c.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Notiz fehlgeschlagen");
    } finally {
      setBusy(null);
    }
  }

  async function onDecide(
    c: Candidate,
    decision: "invite" | "reject" | "pool",
  ) {
    setBusy(decision);
    setError(null);
    try {
      const next = await postDecision(c.id, {
        decision,
        note: decisionNote.trim() || undefined,
        reasonCodes,
        overrideOpenPoints: overrideOpen || openAck,
        overrideReason: overrideReason.trim() || undefined,
      });
      upsertCandidate(next);
      setConfirmDecision(null);
      setBanner(
        decision === "invite"
          ? "Eingeladen. Kommunikations-Stub gesendet."
          : decision === "pool"
            ? "In Talentpool. Grundcodes gespeichert."
            : "Abgesagt. Grundcodes und Stub-Mail gespeichert.",
      );
      await refreshSide(c.id);
      if (decision === "invite") setTab("interview");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Entscheidung fehlgeschlagen");
    } finally {
      setBusy(null);
    }
  }

  async function onSendTemplate(c: Candidate, templateId: string) {
    setBusy(`msg-${templateId}`);
    try {
      await sendMessage(c.id, templateId);
      setBanner("Nachricht als Stub gesendet (Audit).");
      await refreshSide(c.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Senden fehlgeschlagen");
    } finally {
      setBusy(null);
    }
  }

  async function onSchedule(c: Candidate) {
    setBusy("schedule");
    try {
      await scheduleInterview(c.id, {
        scheduledAt: new Date(interviewAt).toISOString(),
        location: interviewLocation,
      });
      const fresh = await fetchCandidate(c.id);
      upsertCandidate(fresh);
      setBanner("Interview geplant.");
      await refreshSide(c.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Planen fehlgeschlagen");
    } finally {
      setBusy(null);
    }
  }

  async function onInterviewOutcome(
    c: Candidate,
    interviewId: string,
    outcome: "proceed" | "reject" | "pool" | "undecided",
  ) {
    setBusy(`int-${outcome}`);
    try {
      await completeInterview(c.id, {
        interviewId,
        outcome,
        notes: interviewNotes.trim() || undefined,
      });
      const fresh = await fetchCandidate(c.id);
      upsertCandidate(fresh);
      setBanner(`Interview: ${outcome}`);
      await refreshSide(c.id);
      if (outcome === "proceed") setTab("offer");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update fehlgeschlagen");
    } finally {
      setBusy(null);
    }
  }

  async function onOfferAction(
    c: Candidate,
    action: "send" | "accept" | "decline" | "hire",
  ) {
    setBusy(`offer-${action}`);
    try {
      const result = await updateOffer(c.id, action);
      upsertCandidate(result.candidate);
      setOffer(result.offer);
      setBanner(`Angebot: ${action}`);
      await refreshSide(c.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Angebot fehlgeschlagen");
    } finally {
      setBusy(null);
    }
  }

  function toggleReason(code: string) {
    setReasonCodes((prev) =>
      prev.includes(code) ? prev.filter((x) => x !== code) : [...prev, code],
    );
  }

  const screeningDone =
    candidate.status !== "NEW" &&
    candidate.status !== "INCOMPLETE" &&
    candidate.status !== "ON_HOLD" &&
    candidate.status !== "PLANNED" &&
    candidate.status !== "CALL_READY" &&
    candidate.status !== "IN_CALL" &&
    candidate.status !== "PROFILE_READY";
  const inCall = candidate.status === "IN_CALL";
  const codes =
    confirmDecision === "reject"
      ? REJECT_REASON_CODES
      : confirmDecision === "pool"
        ? POOL_REASON_CODES
        : INVITE_REASON_CODES;

  const tabs: { id: TabId; label: string }[] = [
    { id: "overview", label: "Übersicht" },
    { id: "comms", label: "Kommunikation" },
    { id: "interview", label: "Interview" },
    { id: "offer", label: "Angebot" },
    { id: "audit", label: "Audit" },
  ];

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap gap-3 text-sm">
              <Link href="/pipeline" className="underline-offset-4 hover:underline">
                ← Bewerbungen
              </Link>
              {neighbors.prevId ? (
                <Link
                  href={`/candidates/${neighbors.prevId}`}
                  className="underline-offset-4 hover:underline"
                >
                  Vorherige
                </Link>
              ) : null}
              {neighbors.nextId ? (
                <Link
                  href={`/candidates/${neighbors.nextId}`}
                  className="underline-offset-4 hover:underline"
                >
                  Nächste
                </Link>
              ) : null}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-[length:var(--type-2xl)] font-semibold tracking-tight">
                {candidate.fullName}
              </h1>
              <CandidateStatusPill status={candidate.status} />
            </div>
            <p className="text-sm text-[var(--terminal-muted)]">
              {candidate.email}
              {candidate.phone ? ` · ${candidate.phone}` : ""} · {candidate.source}{" "}
              · {candidate.assigneeId ?? "-"} · {formatAtDate(candidate.updatedAt)}
            </p>
            <p className="text-xs text-[var(--terminal-muted)]">
              <Link
                href={`/jobs/${candidate.jobId}`}
                className="underline-offset-4 hover:underline"
              >
                {candidate.roleTitle}
              </Link>{" "}
              · req {candidate.requirementsVersionId}
              {candidate.startDate ? ` · Start ${candidate.startDate}` : ""}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {candidate.status === "INCOMPLETE" ? (
              <Button disabled={busy === "complete"} onClick={() => onComplete(candidate)}>
                {busy === "complete" ? "…" : "Dokumente vollständig"}
              </Button>
            ) : null}
            {candidate.status === "NEW" || candidate.status === "INCOMPLETE" ? (
              <Button
                variant="secondary"
                disabled={busy === "hold"}
                onClick={() => onHold(candidate)}
              >
                Pausieren
              </Button>
            ) : null}
            {candidate.status === "NEW" ? (
              <Button disabled={busy === "reload"} onClick={() => onReload(candidate)}>
                {busy === "reload" ? "…" : "Neu laden"}
              </Button>
            ) : null}
            {candidate.hasCv ? (
              <a
                href={`/candidates/${candidate.id}/cv.pdf`}
                target="_blank"
                rel="noopener noreferrer"
                className={cn(buttonVariants({ variant: "outline" }), "inline-flex h-9 items-center gap-2 px-4 text-[12px]")}
              >
                <FileText size={14} strokeWidth={1.5} aria-hidden="true" />
                PDF öffnen ↗
              </a>
            ) : null}
            {candidate.status === "PLANNED" || candidate.status === "CALL_READY" ? (
              <Button
                variant={candidate.callBlocker ? "outline" : "default"}
                className="h-9 gap-2 px-4 text-[12px]"
                disabled={busy === "call" || Boolean(candidate.callBlocker)}
                title={candidate.callBlocker ?? undefined}
                onClick={() => onCall(candidate)}
              >
                <Phone size={14} strokeWidth={1.5} aria-hidden="true" />
                {busy === "call" ? "…" : candidate.callBlocker ? `Kein Anruf: ${candidate.callBlocker}` : "Anruf-Link erstellen"}
              </Button>
            ) : null}
            {candidate.status === "PROFILE_READY" ? (
              <a
                href="#decide"
                className={cn(buttonVariants(), "inline-flex h-9 items-center px-4 text-[12px]")}
              >
                Entscheiden
              </a>
            ) : null}
          </div>
        </div>

        {banner ? (
          <p role="status" className="border border-[var(--terminal-line)] px-3 py-2 text-sm">
            {banner}
          </p>
        ) : null}
        {error ? (
          <p role="alert" className="border border-[var(--line)] bg-[var(--canvas)] px-3 py-2 text-[12px] text-[var(--ink)]">
            {error}
          </p>
        ) : null}

        {candidate.duplicateClusterId ? (
          <p className="border border-[var(--line)] bg-[var(--canvas)] px-3 py-2 text-[12px] text-[var(--ink)]">
            Mögliches Duplikat (Cluster {candidate.duplicateClusterId}).
          </p>
        ) : null}

        {inCall ? (
          <p className="border border-[var(--terminal-line)] px-3 py-2 text-sm">
            Anruf läuft. Entscheidungen sind gesperrt, bis das Profil bereit ist.
          </p>
        ) : null}

        <div className="flex gap-1 overflow-x-auto border-b border-[var(--terminal-line)]">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={cn(
                "min-h-11 shrink-0 px-3 text-sm",
                tab === t.id
                  ? "border-b-2 border-[var(--terminal-accent)] font-medium"
                  : "text-[var(--terminal-muted)]",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>

        {tab === "overview" ? (
          <div className="space-y-8">
            {candidate.status === "NEW" && candidate.preprocessingHint ? (
              <section className="space-y-2 border border-[var(--terminal-line)] p-4">
                <h2 className="text-lg font-semibold">Vorverarbeitung</h2>
                <p className="text-xs tracking-tight text-[var(--terminal-muted)]">
                  {candidate.preprocessingHint}
                </p>
              </section>
            ) : null}

            {(call ||
              candidate.status === "CALL_READY" ||
              candidate.status === "IN_CALL" ||
              candidate.activeCallId) && (
              <section className="space-y-3 border border-[var(--terminal-line)] p-4">
                <h2 className="text-lg font-semibold">Anruf</h2>
                {call ? (
                  <dl className="grid gap-2 text-sm sm:grid-cols-2">
                    <div>
                      <dt className="text-xs text-[var(--terminal-muted)]">Status</dt>
                      <dd>{callStatusLabel(call.status)}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-[var(--terminal-muted)]">Provider</dt>
                      <dd>{call.provider}</dd>
                    </div>
                    <div className="sm:col-span-2">
                      <dt className="text-xs text-[var(--terminal-muted)]">
                        Kandidaten-Link
                      </dt>
                      <dd className="break-all">
                        {safeHttpUrl(call.candidateCallUrl) ? (
                          <span className="flex flex-wrap items-center gap-2">
                            <a
                              className="underline"
                              href={safeHttpUrl(call.candidateCallUrl)!}
                              target="_blank"
                              rel="noopener noreferrer"
                            >
                              {call.candidateCallUrl}
                            </a>
                            <Button
                              type="button"
                              variant="secondary"
                              onClick={() => {
                                const url = safeHttpUrl(call.candidateCallUrl);
                                if (url) void navigator.clipboard.writeText(url);
                                setBanner("Anruf-Link kopiert.");
                              }}
                            >
                              Kopieren
                            </Button>
                            <a
                              className={cn(buttonVariants(), "inline-flex min-h-11 items-center")}
                              href={safeHttpUrl(call.candidateCallUrl)!}
                              target="_blank"
                              rel="noopener noreferrer"
                            >
                              Öffnen
                            </a>
                          </span>
                        ) : (
                          <span className="text-[var(--terminal-muted)]">
                            Link ungültig oder blockiert
                          </span>
                        )}
                      </dd>
                    </div>
                    {call.invitation ? (
                      <div className="sm:col-span-2">
                        <CallInvitationNotice name={candidate.fullName} invitation={call.invitation} />
                      </div>
                    ) : null}
                    {call.planProgress ? (
                      <div>
                        <dt className="text-xs text-[var(--terminal-muted)]">
                          Plan-Fortschritt
                        </dt>
                        <dd className="tabular-nums">
                          {call.planProgress.current} / {call.planProgress.total}
                        </dd>
                      </div>
                    ) : null}
                  </dl>
                ) : (
                  <p className="text-sm text-[var(--terminal-muted)]">
                    Call-ID: {candidate.activeCallId ?? "-"}
                  </p>
                )}
              </section>
            )}

            {!candidate.profile ? <NoProfileNotice candidate={candidate} /> : null}

            <details
              key={candidate.profile ? "with-profile" : "no-profile"}
              open={!candidate.profile}
              className="group space-y-6 [&>summary]:list-none"
            >
              <summary className="cursor-pointer text-sm text-[var(--terminal-muted)] hover:text-[var(--ink)]">
                {candidate.profile
                  ? "Vor dem Anruf: Lebenslauf-Analyse, Abdeckung und Gesprächsplan anzeigen ▾"
                  : "Vor dem Anruf: Lebenslauf-Analyse, Abdeckung und Gesprächsplan"}
              </summary>
            {candidate.cvAnalysis ? <CvAnalysisSection analysis={candidate.cvAnalysis} source={candidate.analysisSource} /> : null}

            {candidate.requirementCoverage && candidate.requirementCoverage.length > 0 ? (
              <section className="space-y-2">
                <h2 className="text-lg font-semibold">Abdeckung im Lebenslauf</h2>
                <ul className="border border-[var(--terminal-line)] p-4 text-sm">
                  {candidate.requirementCoverage.map((row) => (
                    <li key={row.requirementId} className="flex flex-wrap gap-2 py-1">
                      <span className="tabular-nums">{row.requirementId}</span>
                      <span>{coverageLabel(row.coverage)}</span>
                      {row.note ? (
                        <span className="text-[var(--terminal-muted)]">{row.note}</span>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}

            {candidate.planQuestions.length > 0 ? (
              <section className="space-y-3">
                <h2 className="text-lg font-semibold">Gesprächsplan</h2>
                <ol className="space-y-2 border border-[var(--terminal-line)] p-4">
                  {candidate.planQuestions.map((q, index) => (
                    <li key={q.id} className="grid gap-1 sm:grid-cols-[3rem_1fr]">
                      <span className="text-xs tabular-nums text-[var(--terminal-muted)]">
                        {index + 1}. {q.id}
                      </span>
                      <div>
                        <p className="text-sm">{q.text}</p>
                        <p className="text-xs text-[var(--terminal-muted)]">
                          Anforderung {q.requirementId ?? "-"} · {questionSourceLabel(q.source)} ·{" "}
                          {q.language.toUpperCase()} · max {q.maxSeconds}s
                        </p>
                      </div>
                    </li>
                  ))}
                </ol>
              </section>
            ) : null}
            </details>

            {candidate.profile &&
            (blockers.openPoints.length > 0 ||
              blockers.mustUndiscussed.length > 0) ? (
              <section className="space-y-3 border border-[var(--terminal-line)] p-4">
                <h2 className="text-lg font-semibold">Offene Punkte / Blocker</h2>
                <ul className="list-disc space-y-1 pl-5 text-sm">
                  {blockers.mustUndiscussed.map((item) => (
                    <li key={item}>Muss nicht besprochen: {item}</li>
                  ))}
                  {blockers.openPoints.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="secondary"
                    disabled={busy === "ack" || openAck}
                    onClick={() => onAck(candidate)}
                  >
                    {openAck ? "Bestätigt" : "Als gelesen bestätigen"}
                  </Button>
                  <label className="flex min-h-11 items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={overrideOpen}
                      onChange={(e) => setOverrideOpen(e.target.checked)}
                    />
                    Override (mit Begründung)
                  </label>
                </div>
                {overrideOpen ? (
                  <textarea
                    value={overrideReason}
                    onChange={(e) => setOverrideReason(e.target.value)}
                    rows={2}
                    className="w-full border border-[var(--terminal-line)] px-3 py-2 text-sm"
                    placeholder="Override-Begründung"
                  />
                ) : null}
              </section>
            ) : null}

            {!candidate.profile ? null : (
              <>
                <section className="space-y-3">
                  <div className="flex flex-wrap items-end justify-between gap-2">
                    <h2 className="text-lg font-semibold">Profil für HR</h2>
                    <p className="text-xs text-[var(--terminal-muted)]">
                      {candidate.profile.source} · {candidate.profile.version} ·
                      keine Bewertung
                    </p>
                  </div>
                  <div className="space-y-3">
                    {candidate.profile.requirements.map((req) => (
                      <article
                        key={req.id}
                        className="border border-[var(--terminal-line)] p-4"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-sm font-semibold">{req.label}</h3>
                          <RequirementStatusPill status={req.status} />
                          <span className="text-xs text-[var(--terminal-muted)]">
                            {kindLabel(req.kind)}
                          </span>
                        </div>
                        {req.cvNote ? (
                          <p className="mt-2 text-sm text-[var(--terminal-muted)]">
                            CV: {req.cvNote}
                          </p>
                        ) : null}
                        {req.facts.length > 0 ? (
                          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
                            {req.facts.map((fact) => (
                              <li key={fact}>{fact}</li>
                            ))}
                          </ul>
                        ) : null}
                        {req.quotes.map((quote) => (
                          <blockquote
                            key={`${quote.turnId}-${quote.text}`}
                            className="mt-3 border-l-2 border-[var(--terminal-line)] pl-3 text-sm italic"
                          >
                            {quote.turnId ? (
                              <a className="underline" href={`#turn-${quote.turnId}`}>
                                „{quote.text}“
                              </a>
                            ) : (
                              <>„{quote.text}“</>
                            )}
                            <span className="mt-1 block text-xs not-italic text-[var(--terminal-muted)]">
                              {quote.source ?? "call"} · Turn {quote.turnId}
                              {quote.sourceLocator
                                ? ` · ${quote.sourceLocator}`
                                : ""}
                            </span>
                          </blockquote>
                        ))}
                      </article>
                    ))}
                  </div>
                </section>

                {candidate.profile.logistics ? (
                  <section className="space-y-3">
                    <h2 className="text-lg font-semibold">Logistik</h2>
                    <dl className="grid gap-3 border border-[var(--terminal-line)] p-4 text-sm sm:grid-cols-2">
                      <div>
                        <dt className="text-xs text-[var(--terminal-muted)]">
                          Start
                        </dt>
                        <dd>
                          {candidate.profile.logistics.earliestStartDate ??
                            candidate.profile.logistics.earliestStartText ??
                            "-"}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-xs text-[var(--terminal-muted)]">
                          Stunden
                        </dt>
                        <dd className="tabular-nums">
                          {candidate.profile.logistics.hoursPerWeek ?? "-"}
                        </dd>
                      </div>
                      <div className="sm:col-span-2">
                        <dt className="text-xs text-[var(--terminal-muted)]">
                          Form
                        </dt>
                        <dd>
                          {candidate.profile.logistics.workFormatNote ?? "-"}
                        </dd>
                      </div>
                    </dl>
                  </section>
                ) : null}

                {candidate.profile.differencesFromCv.length > 0 ? (
                  <section className="space-y-3">
                    <h2 className="text-lg font-semibold">Abweichungen vom Lebenslauf</h2>
                    <ul className="space-y-3">
                      {candidate.profile.differencesFromCv.map((diff) => (
                        <li key={`${diff.topic}-${diff.quote}`} className="border border-[var(--terminal-line)] p-4 text-sm">
                          <p className="font-medium">{diff.topic}</p>
                          <p className="mt-1">Lebenslauf: {diff.cvSays}</p>
                          <p>Im Anruf: {diff.candidateSaid}</p>
                          {diff.quote ? (
                            <p className="mt-2 italic">
                              {diff.quoteTurnId ? (
                                <a className="underline" href={`#turn-${diff.quoteTurnId}`}>
                                  „{diff.quote}“
                                </a>
                              ) : (
                                <>„{diff.quote}“</>
                              )}
                            </p>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  </section>
                ) : null}

                {candidate.profile.gapsClarified.length > 0 ? (
                  <section className="space-y-2">
                    <h2 className="text-lg font-semibold">Geklärte Lücken</h2>
                    <ul className="space-y-2 text-sm">
                      {candidate.profile.gapsClarified.map((gap) => (
                        <li key={gap.id}>
                          <span className="tabular-nums">{gap.id}</span> {gap.explanation}
                          {(gap.quotes ?? []).map((quote) =>
                            quote.turnId ? (
                              <a key={quote.turnId} className="ml-2 underline" href={`#turn-${quote.turnId}`}>
                                Turn {quote.turnId}
                              </a>
                            ) : null,
                          )}
                        </li>
                      ))}
                    </ul>
                  </section>
                ) : null}
              </>
            )}

            {candidate.transcript && candidate.transcript.length > 0 ? (
              <section id="transcript" className="space-y-3">
                <h2 className="text-lg font-semibold">Transkript</h2>
                <ol className="space-y-3 border border-[var(--terminal-line)] p-4">
                  {candidate.transcript.map((turn) => (
                    <li key={turn.turnId} id={`turn-${turn.turnId}`} className="scroll-mt-24 text-sm">
                      <p className="text-xs text-[var(--terminal-muted)]">
                        {turn.turnId} · {turn.speaker}
                        {turn.lang ? ` · ${turn.lang}` : ""}
                      </p>
                      <p>{turn.text}</p>
                    </li>
                  ))}
                </ol>
              </section>
            ) : null}

            {[candidate.langfuseUrl, ...Object.values(candidate.langfuseUrls ?? {})].some((u) => safeHttpUrl(u ?? undefined)) ? (
              <section className="space-y-2">
                <h2 className="text-lg font-semibold">Langfuse</h2>
                <ul className="space-y-1 text-sm">
                  {(
                    [
                      ["Profil", candidate.langfuseUrls?.profile ?? candidate.langfuseUrl],
                      ["Anruf", candidate.langfuseUrls?.call],
                      ["Plan", candidate.langfuseUrls?.plan],
                      ["Lebenslauf", candidate.langfuseUrls?.cv],
                    ] as const
                  ).map(([label, url]) => {
                    const safe = safeHttpUrl(url ?? undefined);
                    if (!safe) return null;
                    return (
                      <li key={label}>
                        <a className="underline" href={safe} target="_blank" rel="noopener noreferrer">
                          {label}
                        </a>
                      </li>
                    );
                  })}
                </ul>
              </section>
            ) : null}

            <section className="space-y-3 border border-[var(--terminal-line)] p-4">
              <h2 className="text-lg font-semibold">Interne Notizen</h2>
              <ul className="space-y-2 text-sm">
                {notes.length === 0 ? (
                  <li className="text-[var(--terminal-muted)]">Noch keine Notizen.</li>
                ) : (
                  notes.map((n) => (
                    <li
                      key={n.id}
                      className="border-b border-[var(--terminal-line)] py-2"
                    >
                      <p>{n.body}</p>
                      <p className="text-xs text-[var(--terminal-muted)]">
                        {n.authorId} · {formatAtDate(n.createdAt)}
                      </p>
                    </li>
                  ))
                )}
              </ul>
              <textarea
                value={noteDraft}
                onChange={(e) => setNoteDraft(e.target.value)}
                rows={2}
                className="w-full border border-[var(--terminal-line)] px-3 py-2 text-sm"
                placeholder="Interne Notiz"
              />
              <Button
                variant="secondary"
                disabled={busy === "note" || !noteDraft.trim()}
                onClick={() => onAddNote(candidate)}
              >
                Notiz speichern
              </Button>
            </section>

            <section
              id="decide"
              className="scroll-mt-20 space-y-4 border border-[var(--terminal-line)] p-4"
            >
              <div>
                <h2 className="text-lg font-semibold">Vorentscheid</h2>
                <p className="mt-1 text-sm text-[var(--terminal-muted)]">
                  Einladen · Absagen · Talentpool. Nur Menschen. Kein Score.
                </p>
              </div>

              {screeningDone && candidate.decisionRecord ? (
                <div className="space-y-1 text-sm">
                  <p>
                    Festgehalten:{" "}
                    <strong>
                      {candidate.decisionRecord.decision === "invite"
                        ? "Eingeladen"
                        : candidate.decisionRecord.decision === "pool"
                          ? "Talentpool"
                          : "Abgesagt"}
                    </strong>
                  </p>
                  <p className="text-[var(--terminal-muted)]">
                    Von {candidate.decisionRecord.decidedBy} ·{" "}
                    {formatAtDate(candidate.decisionRecord.decidedAt)} · Profil{" "}
                    {candidate.decisionRecord.profileVersionAtDecision}
                  </p>
                  {candidate.decisionRecord.reasonCodes.length > 0 ? (
                    <p>Gründe: {candidate.decisionRecord.reasonCodes.join(", ")}</p>
                  ) : null}
                </div>
              ) : (
                <>
                  {decideBlocked ? (
                    <p className="text-sm text-[var(--terminal-muted)]">
                      Einladen/Pool gesperrt, bis offene Muss-Punkte bestätigt oder
                      Override gesetzt sind. Absagen bleibt möglich.
                    </p>
                  ) : null}
                  <label className="block space-y-1.5">
                    <span className="text-sm font-medium">Entscheidungsnotiz</span>
                    <textarea
                      value={decisionNote}
                      onChange={(e) => setDecisionNote(e.target.value)}
                      rows={3}
                      disabled={inCall}
                      className="w-full border border-[var(--terminal-line)] px-3 py-2 text-sm"
                    />
                  </label>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      disabled={
                        inCall ||
                        busy !== null ||
                        candidate.status !== "PROFILE_READY" ||
                        decideBlocked
                      }
                      onClick={() => {
                        setConfirmDecision("invite");
                        setReasonCodes([]);
                      }}
                    >
                      Einladen
                    </Button>
                    <Button
                      variant="secondary"
                      disabled={
                        inCall ||
                        busy !== null ||
                        candidate.status !== "PROFILE_READY" ||
                        decideBlocked
                      }
                      onClick={() => {
                        setConfirmDecision("pool");
                        setReasonCodes([]);
                      }}
                    >
                      Talentpool
                    </Button>
                    <Button
                      variant="outline"
                      disabled={
                        inCall ||
                        busy !== null ||
                        candidate.status !== "PROFILE_READY"
                      }
                      onClick={() => {
                        setConfirmDecision("reject");
                        setReasonCodes([]);
                      }}
                    >
                      Absagen
                    </Button>
                  </div>
                </>
              )}

              {confirmDecision ? (
                <div className="space-y-3 border border-[var(--terminal-line)] p-3">
                  <p className="text-sm font-medium">
                    Bestätigen:{" "}
                    {confirmDecision === "invite"
                      ? "Einladen"
                      : confirmDecision === "pool"
                        ? "Talentpool"
                        : "Absagen"}
                  </p>
                  <p className="text-sm text-[var(--terminal-muted)]">
                    Profilversion: {candidate.profile?.version ?? "none"} · Offene
                    Punkte: {blockers.openPoints.length}
                  </p>
                  <fieldset className="space-y-2">
                    <legend className="text-sm font-medium">Grundcodes</legend>
                    {codes.map((r) => (
                      <label
                        key={r.code}
                        className="flex items-center gap-2 text-sm"
                      >
                        <input
                          type="checkbox"
                          checked={reasonCodes.includes(r.code)}
                          onChange={() => toggleReason(r.code)}
                        />
                        {r.label}
                      </label>
                    ))}
                  </fieldset>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      disabled={busy !== null}
                      onClick={() => onDecide(candidate, confirmDecision)}
                    >
                      {busy === confirmDecision ? "…" : "Endgültig speichern"}
                    </Button>
                    <Button
                      variant="ghost"
                      onClick={() => setConfirmDecision(null)}
                    >
                      Abbrechen
                    </Button>
                  </div>
                  {error ? (
                    <p role="alert" className="border border-[var(--line)] bg-[var(--canvas)] px-3 py-2 text-[12px] text-[var(--ink)]">
                      {error}
                    </p>
                  ) : null}
                </div>
              ) : null}
            </section>
          </div>
        ) : null}

        {tab === "comms" ? (
          <div className="space-y-6">
            <section className="space-y-3">
              <h2 className="text-lg font-semibold">Vorlagen senden (Stub)</h2>
              <p className="text-sm text-[var(--terminal-muted)]">
                Kein echter Versand - Eintrag im Audit und Nachrichtenverlauf.
              </p>
              <div className="flex flex-wrap gap-2">
                {COMM_TEMPLATES.map((t) => (
                  <Button
                    key={t.id}
                    variant="secondary"
                    disabled={busy === `msg-${t.id}`}
                    onClick={() => onSendTemplate(candidate, t.id)}
                  >
                    {t.label}
                  </Button>
                ))}
              </div>
            </section>
            <section className="space-y-3">
              <h2 className="text-lg font-semibold">Verlauf</h2>
              {messages.length === 0 ? (
                <p className="text-sm text-[var(--terminal-muted)]">
                  Noch keine Nachrichten.
                </p>
              ) : (
                <ul className="space-y-3">
                  {messages.map((m) => (
                    <li
                      key={m.id}
                      className="border border-[var(--terminal-line)] bg-[var(--terminal-surface)] p-4 text-sm"
                    >
                      <p className="font-medium">{m.subject}</p>
                      <p className="text-xs text-[var(--terminal-muted)]">
                        {m.channel} · {m.status} · {m.templateId} ·{" "}
                        {formatAtDate(m.createdAt)}
                      </p>
                      <pre className="mt-2 whitespace-pre-wrap font-sans text-[var(--terminal-muted)]">
                        {m.body}
                      </pre>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        ) : null}

        {tab === "interview" ? (
          <div className="space-y-6">
            <section className="space-y-3 border border-[var(--terminal-line)] p-4">
              <h2 className="text-lg font-semibold">Interview planen</h2>
              {candidate.status !== "INVITED" &&
              candidate.status !== "INTERVIEW_SCHEDULED" &&
              candidate.status !== "INTERVIEW_DONE" ? (
                <p className="text-sm text-[var(--terminal-muted)]">
                  Erst nach Vorentscheid „Einladen“ verfügbar.
                </p>
              ) : (
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="block space-y-1 text-sm">
                    <span>Termin</span>
                    <input
                      type="datetime-local"
                      className="min-h-11 w-full border border-[var(--line)] bg-[var(--bg)] px-3 text-[var(--terminal-ink)]"
                      value={interviewAt}
                      onChange={(e) => setInterviewAt(e.target.value)}
                    />
                  </label>
                  <label className="block space-y-1 text-sm">
                    <span>Ort</span>
                    <input
                      className="min-h-11 w-full border border-[var(--line)] bg-[var(--bg)] px-3 text-[var(--terminal-ink)]"
                      value={interviewLocation}
                      onChange={(e) => setInterviewLocation(e.target.value)}
                    />
                  </label>
                  <Button
                    className="sm:col-span-2"
                    disabled={busy === "schedule"}
                    onClick={() => onSchedule(candidate)}
                  >
                    {busy === "schedule" ? "…" : "Termin speichern"}
                  </Button>
                </div>
              )}
            </section>

            <section className="space-y-3">
              <h2 className="text-lg font-semibold">Runden</h2>
              {interviews.length === 0 ? (
                <p className="text-sm text-[var(--terminal-muted)]">
                  Noch kein Interview geplant.
                </p>
              ) : (
                <ul className="space-y-3">
                  {interviews.map((round) => (
                    <li
                      key={round.id}
                      className="space-y-3 border border-[var(--terminal-line)] p-4 text-sm"
                    >
                      <p className="font-medium">
                        {round.scheduledAt
                          ? formatAtDate(round.scheduledAt)
                          : "Ohne Termin"}{" "}
                        · {round.status}
                        {round.outcome ? ` · ${round.outcome}` : ""}
                      </p>
                      <p className="text-[var(--terminal-muted)]">
                        {round.location} · {round.interviewers.join(", ")}
                      </p>
                      {round.status === "planned" ? (
                        <>
                          <textarea
                            rows={2}
                            className="w-full border border-[var(--terminal-line)] px-3 py-2"
                            placeholder="Protokoll / HM-Notizen (Fakten)"
                            value={interviewNotes}
                            onChange={(e) => setInterviewNotes(e.target.value)}
                          />
                          <div className="flex flex-wrap gap-2">
                            <Button
                              disabled={busy !== null}
                              onClick={() =>
                                onInterviewOutcome(candidate, round.id, "proceed")
                              }
                            >
                              Weiter → Angebot
                            </Button>
                            <Button
                              variant="secondary"
                              disabled={busy !== null}
                              onClick={() =>
                                onInterviewOutcome(candidate, round.id, "pool")
                              }
                            >
                              Pool
                            </Button>
                            <Button
                              variant="outline"
                              disabled={busy !== null}
                              onClick={() =>
                                onInterviewOutcome(candidate, round.id, "reject")
                              }
                            >
                              Absagen
                            </Button>
                          </div>
                        </>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        ) : null}

        {tab === "offer" ? (
          <div className="space-y-6">
            <section className="space-y-3 border border-[var(--terminal-line)] p-4">
              <h2 className="text-lg font-semibold">Angebotspaket</h2>
              {!offer &&
              candidate.status !== "OFFER_DRAFT" &&
              candidate.status !== "OFFER_SENT" &&
              candidate.status !== "OFFER_ACCEPTED" &&
              candidate.status !== "OFFER_DECLINED" &&
              candidate.status !== "HIRED" ? (
                <p className="text-sm text-[var(--terminal-muted)]">
                  Nach Interview-Outcome „Weiter“ erscheint hier der Entwurf.
                </p>
              ) : offer ? (
                <>
                  <dl className="grid gap-2 text-sm sm:grid-cols-2">
                    <div>
                      <dt className="text-xs text-[var(--terminal-muted)]">Titel</dt>
                      <dd>{offer.title}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-[var(--terminal-muted)]">Status</dt>
                      <dd>{offer.status}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-[var(--terminal-muted)]">Gehalt</dt>
                      <dd>{offer.salaryText}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-[var(--terminal-muted)]">Start</dt>
                      <dd>{offer.startDate ?? "-"}</dd>
                    </div>
                  </dl>
                  <div className="flex flex-wrap gap-2">
                    {offer.status === "draft" ? (
                      <Button
                        disabled={busy !== null}
                        onClick={() => onOfferAction(candidate, "send")}
                      >
                        Angebot senden (Stub)
                      </Button>
                    ) : null}
                    {offer.status === "sent" ? (
                      <>
                        <Button
                          disabled={busy !== null}
                          onClick={() => onOfferAction(candidate, "accept")}
                        >
                          Kandidat nimmt an
                        </Button>
                        <Button
                          variant="outline"
                          disabled={busy !== null}
                          onClick={() => onOfferAction(candidate, "decline")}
                        >
                          Kandidat lehnt ab
                        </Button>
                      </>
                    ) : null}
                    {(offer.status === "accepted" ||
                      candidate.status === "OFFER_ACCEPTED") &&
                    candidate.status !== "HIRED" ? (
                      <Button
                        disabled={busy !== null}
                        onClick={() => onOfferAction(candidate, "hire")}
                      >
                        Einstellung abschließen
                      </Button>
                    ) : null}
                    {candidate.status === "HIRED" ? (
                      <p className="text-sm font-medium">
                        Eingestellt · Start {candidate.startDate ?? offer.startDate}
                      </p>
                    ) : null}
                  </div>
                </>
              ) : (
                <p className="text-sm text-[var(--terminal-muted)]">
                  Noch kein Angebot.
                </p>
              )}
            </section>
          </div>
        ) : null}

        {tab === "audit" ? (
          <section className="space-y-3">
            <h2 className="text-lg font-semibold">Aktivität / Audit</h2>
            <ol className="space-y-2 border border-[var(--terminal-line)] p-4 text-sm">
              {events.length === 0 ? (
                <li className="text-[var(--terminal-muted)]">Keine Events.</li>
              ) : (
                events.map((e) => (
                  <li
                    key={e.eventId}
                    className="grid gap-1 sm:grid-cols-[10rem_1fr]"
                  >
                    <span className="text-xs tabular-nums text-[var(--terminal-muted)]">
                      {formatAtDate(e.occurredAt)}
                    </span>
                    <div>
                      <p className="font-medium">{eventTypeLabel(e.eventType)}</p>
                      <p className="text-xs text-[var(--terminal-muted)]">
                        {e.actorType}:{e.actorId} · {JSON.stringify(e.payload)}
                      </p>
                    </div>
                  </li>
                ))
              )}
            </ol>
          </section>
        ) : null}
      </div>
    </AppShell>
  );
}
