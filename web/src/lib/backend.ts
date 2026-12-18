/**
 * Integration seam for the call-agent backend (P1/P2).
 * Sample mode: Next `/api/*` + runtime.ts
 * Backend mode: NEXT_PUBLIC_API_BASE is a relative prefix (usually `/terminal`).
 * Next proxies FastAPI. The browser stays on this origin. See INTEGRATION.md.
 */

import type {
  ActivityEvent,
  CallSession,
  Candidate,
  CommMessage,
  Decision,
  IntakePayload,
  InternalNote,
  InterviewRound,
  JobPosting,
  OfferPackage,
} from "@/lib/types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") ?? "";

function local(path: string) {
  return API_BASE ? `${API_BASE}${path}` : `/api${path}`;
}

export function backendConfigured(): boolean {
  return Boolean(API_BASE);
}

export function apiBaseUrl(): string | null {
  return API_BASE || null;
}

export async function parseJob(input: { text?: string; url?: string }): Promise<void> {
  const res = await fetch("/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { detail?: string; error?: string };
    const detail = typeof body.detail === "string" ? body.detail : body.error;
    throw new Error(detail ?? `Parse failed (${res.status})`);
  }
}

export async function uploadCv(
  jobId: string,
  file: File,
): Promise<{ id: number; status: string; hint?: string; name?: string }> {
  const data = new FormData();
  data.append("file", file, file.name);
  const res = await fetch(`/jobs/${jobId}/candidates`, {
    method: "POST",
    body: data,
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { detail?: string; error?: string };
    const detail = typeof body.detail === "string" ? body.detail : body.error;
    throw new Error(detail ?? `Upload failed (${res.status})`);
  }
  return (await res.json()) as { id: number; status: string; hint?: string; name?: string };
}

/** Probe FastAPI (or sample /api/health) for integration checks. */
export async function probeBackendHealth(): Promise<{
  ok: boolean;
  mode: string;
  detail?: string;
  voiceProvider?: string;
  livekitConfigured?: boolean;
  langfuseConfigured?: boolean;
}> {
  try {
    const res = await fetch(local("/health"), { cache: "no-store" });
    if (!res.ok) {
      return { ok: false, mode: API_BASE ? "backend" : "sample", detail: `HTTP ${res.status}` };
    }
    const body = (await res.json()) as {
      ok?: boolean;
      mode?: string;
      voiceProvider?: string;
      livekitConfigured?: boolean;
      langfuseConfigured?: boolean;
    };
    return {
      ok: Boolean(body.ok),
      mode: body.mode ?? (API_BASE ? "backend" : "sample"),
      voiceProvider: body.voiceProvider,
      livekitConfigured: body.livekitConfigured,
      langfuseConfigured: body.langfuseConfigured,
    };
  } catch (err) {
    return {
      ok: false,
      mode: API_BASE ? "backend" : "sample",
      detail: err instanceof Error ? err.message : "unreachable",
    };
  }
}

export async function fetchDashboard() {
  const res = await fetch(local("/dashboard"), { cache: "no-store" });
  if (!res.ok) throw new Error(`Dashboard failed (${res.status})`);
  return (await res.json()) as {
    total: number;
    intake: number;
    clarification: number;
    interview: number;
    offer: number;
    hired: number;
    rejected: number;
    pooled: number;
    readyToDecide: number;
    openJobs: number;
  };
}

export async function fetchJobs(): Promise<JobPosting[]> {
  const res = await fetch(local("/jobs"), { cache: "no-store" });
  if (!res.ok) throw new Error(`Jobs failed (${res.status})`);
  return (await res.json()) as JobPosting[];
}

export async function fetchJob(id: string): Promise<JobPosting> {
  const res = await fetch(local(`/jobs/${id}`), { cache: "no-store" });
  if (!res.ok) throw new Error(`Job failed (${res.status})`);
  return (await res.json()) as JobPosting;
}

export async function postIntake(payload: IntakePayload): Promise<Candidate> {
  const res = await fetch(local("/intake"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(body.error ?? `Intake failed (${res.status})`);
  }
  return (await res.json()) as Candidate;
}

export async function fetchCandidates(): Promise<Candidate[]> {
  const res = await fetch(local("/candidates"), { cache: "no-store" });
  if (!res.ok) throw new Error(`Candidates failed (${res.status})`);
  return (await res.json()) as Candidate[];
}

export async function fetchCandidate(id: string): Promise<Candidate> {
  const res = await fetch(local(`/candidates/${id}`), { cache: "no-store" });
  if (!res.ok) throw new Error(`Candidate failed (${res.status})`);
  return (await res.json()) as Candidate;
}

export async function createCallSession(candidateId: string): Promise<CallSession> {
  const res = await fetch(local(`/candidates/${candidateId}/call`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ allowFallback: true, providerPreference: "auto" }),
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(body.error ?? `Call create failed (${res.status})`);
  }
  return (await res.json()) as CallSession;
}

export async function getCall(callId: string): Promise<CallSession> {
  const res = await fetch(local(`/calls/${callId}`), { cache: "no-store" });
  if (!res.ok) throw new Error(`Call get failed (${res.status})`);
  return (await res.json()) as CallSession;
}

/** Run the intake agent: analyse every waiting application, prepare document requests. */
export async function analyzePending(): Promise<{
  analysed: string[];
  documentsRequested: string[];
  failed: { name: string; reason: string }[];
}> {
  const res = await fetch(local("/analyze-pending"), { method: "POST" });
  if (!res.ok) throw new Error(`Analyse failed (${res.status})`);
  return await res.json();
}

export async function reloadCandidate(candidateId: string): Promise<Candidate> {
  const res = await fetch(local(`/candidates/${candidateId}/reload`), {
    method: "POST",
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(body.error ?? `Reload failed (${res.status})`);
  }
  return (await res.json()) as Candidate;
}

export async function completeIncomplete(candidateId: string): Promise<Candidate> {
  const res = await fetch(local(`/candidates/${candidateId}/complete`), {
    method: "POST",
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(body.error ?? `Complete failed (${res.status})`);
  }
  return (await res.json()) as Candidate;
}

export async function holdCandidate(candidateId: string): Promise<Candidate> {
  const res = await fetch(local(`/candidates/${candidateId}/hold`), {
    method: "POST",
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(body.error ?? `Hold failed (${res.status})`);
  }
  return (await res.json()) as Candidate;
}

export async function postDecision(
  candidateId: string,
  payload: {
    decision: Exclude<Decision, null>;
    note?: string;
    reasonCodes: string[];
    overrideOpenPoints?: boolean;
    overrideReason?: string;
    sendCommunication?: boolean;
  },
): Promise<Candidate> {
  const res = await fetch(local(`/candidates/${candidateId}/decide`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(body.error ?? `Decide failed (${res.status})`);
  }
  return (await res.json()) as Candidate;
}

export async function fetchEvents(candidateId: string): Promise<ActivityEvent[]> {
  const res = await fetch(local(`/candidates/${candidateId}/events`), {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Events failed (${res.status})`);
  return (await res.json()) as ActivityEvent[];
}

export async function fetchNotes(candidateId: string): Promise<InternalNote[]> {
  const res = await fetch(local(`/candidates/${candidateId}/notes`), {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Notes failed (${res.status})`);
  return (await res.json()) as InternalNote[];
}

export async function postNote(
  candidateId: string,
  body: string,
): Promise<InternalNote> {
  const res = await fetch(local(`/candidates/${candidateId}/notes`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ body }),
  });
  if (!res.ok) throw new Error(`Note failed (${res.status})`);
  return (await res.json()) as InternalNote;
}

export async function acknowledgeOpenPoints(candidateId: string) {
  const res = await fetch(local(`/candidates/${candidateId}/ack-open-points`), {
    method: "POST",
  });
  if (!res.ok) throw new Error(`Ack failed (${res.status})`);
  return (await res.json()) as { acknowledgedAt: string; actorId: string };
}

export async function fetchNeighbors(candidateId: string) {
  const res = await fetch(local(`/candidates/${candidateId}/neighbors`), {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Neighbors failed (${res.status})`);
  return (await res.json()) as { prevId: string | null; nextId: string | null };
}

export async function fetchMessages(candidateId: string): Promise<CommMessage[]> {
  const res = await fetch(local(`/candidates/${candidateId}/messages`), {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Messages failed (${res.status})`);
  return (await res.json()) as CommMessage[];
}

export async function sendMessage(
  candidateId: string,
  templateId: string,
): Promise<CommMessage> {
  const res = await fetch(local(`/candidates/${candidateId}/messages`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ templateId }),
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(body.error ?? `Message failed (${res.status})`);
  }
  return (await res.json()) as CommMessage;
}

export async function fetchInterviews(
  candidateId: string,
): Promise<InterviewRound[]> {
  const res = await fetch(local(`/candidates/${candidateId}/interviews`), {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Interviews failed (${res.status})`);
  return (await res.json()) as InterviewRound[];
}

export async function scheduleInterview(
  candidateId: string,
  payload: { scheduledAt: string; location?: string },
): Promise<InterviewRound> {
  const res = await fetch(local(`/candidates/${candidateId}/interviews`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(body.error ?? `Schedule failed (${res.status})`);
  }
  return (await res.json()) as InterviewRound;
}

export async function completeInterview(
  candidateId: string,
  payload: {
    interviewId: string;
    outcome: "proceed" | "reject" | "pool" | "undecided";
    notes?: string;
  },
): Promise<InterviewRound> {
  const res = await fetch(local(`/candidates/${candidateId}/interviews`), {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(body.error ?? `Interview update failed (${res.status})`);
  }
  return (await res.json()) as InterviewRound;
}

export async function fetchOffer(
  candidateId: string,
): Promise<OfferPackage | null> {
  const res = await fetch(local(`/candidates/${candidateId}/offer`), {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Offer failed (${res.status})`);
  return (await res.json()) as OfferPackage | null;
}

export async function updateOffer(
  candidateId: string,
  action: "send" | "accept" | "decline" | "hire",
): Promise<{ candidate: Candidate; offer: OfferPackage }> {
  const res = await fetch(local(`/candidates/${candidateId}/offer`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action }),
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: string };
    throw new Error(body.error ?? `Offer update failed (${res.status})`);
  }
  return (await res.json()) as { candidate: Candidate; offer: OfferPackage };
}
