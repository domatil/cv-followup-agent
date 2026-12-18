import {
  CANDIDATES,
  JOBS,
  SEED_EVENTS,
  SEED_INTERVIEWS,
  SEED_MESSAGES,
  SEED_OFFERS,
} from "@/lib/seed";
import type {
  ActivityEvent,
  CallEventPayload,
  CallSession,
  Candidate,
  CandidateProfile,
  CandidateStatus,
  CommMessage,
  CreateCallRequest,
  DecisionRecord,
  IntakePayload,
  InternalNote,
  InterviewRound,
  JobPosting,
  OfferPackage,
  ProfilePublishPayload,
} from "@/lib/types";
import { COMM_TEMPLATES } from "@/lib/types";
import { safeHttpUrl } from "@/lib/safe-url";

type RuntimeState = {
  jobs: JobPosting[];
  candidates: Candidate[];
  events: ActivityEvent[];
  notes: Array<InternalNote & { candidateId: string }>;
  messages: CommMessage[];
  interviews: InterviewRound[];
  offers: OfferPackage[];
  calls: Record<string, CallSession & { mockStep: number; createdAtMs: number }>;
  openPointAck: Record<string, { acknowledgedAt: string; actorId: string }>;
};

const globalForRuntime = globalThis as unknown as {
  __followUpRuntime?: RuntimeState;
};

function cloneCandidates(): Candidate[] {
  return structuredClone(CANDIDATES);
}

function getState(): RuntimeState {
  if (!globalForRuntime.__followUpRuntime) {
    globalForRuntime.__followUpRuntime = {
      jobs: structuredClone(JOBS),
      candidates: cloneCandidates(),
      events: structuredClone(SEED_EVENTS),
      notes: [],
      messages: structuredClone(SEED_MESSAGES),
      interviews: structuredClone(SEED_INTERVIEWS),
      offers: structuredClone(SEED_OFFERS),
      calls: {},
      openPointAck: {},
    };
  }
  return globalForRuntime.__followUpRuntime;
}

function nowIso() {
  return new Date().toISOString();
}

function slugify(name: string) {
  return name
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[^\w\s-]/g, "")
    .trim()
    .replace(/\s+/g, "_");
}

function pushEvent(
  candidateId: string,
  eventType: ActivityEvent["eventType"],
  payload: Record<string, unknown>,
  actorType: ActivityEvent["actorType"] = "system",
  actorId = "terminal",
) {
  const state = getState();
  state.events.unshift({
    eventId: `evt-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    occurredAt: nowIso(),
    candidateId,
    actorType,
    actorId,
    eventType,
    payload,
  });
}

function setStatus(idx: number, to: CandidateStatus, actor = "system") {
  const state = getState();
  const from = state.candidates[idx].status;
  state.candidates[idx] = {
    ...state.candidates[idx],
    status: to,
    updatedAt: nowIso(),
  };
  pushEvent(
    state.candidates[idx].id,
    "case.status_changed",
    { from, to },
    actor === "hr.demo" ? "human" : "system",
    actor,
  );
}

export function listJobs(): JobPosting[] {
  return getState().jobs.map((j) => ({ ...j }));
}

export function getJob(id?: string): JobPosting {
  const jobs = getState().jobs;
  if (!id) return { ...jobs[0] };
  const job = jobs.find((j) => j.id === id);
  if (!job) throw new Error("job_not_found");
  return { ...job };
}

export function listCandidates(): Candidate[] {
  return getState().candidates.map((c) => ({ ...c }));
}

export function getCandidate(id: string): Candidate | undefined {
  const c = getState().candidates.find((x) => x.id === id || x.slug === id);
  return c
    ? { ...c, profile: c.profile ? structuredClone(c.profile) : undefined }
    : undefined;
}

export function dashboardStats() {
  const candidates = getState().candidates;
  const count = (s: CandidateStatus | CandidateStatus[]) =>
    candidates.filter((c) =>
      Array.isArray(s) ? s.includes(c.status) : c.status === s,
    ).length;
  return {
    total: candidates.length,
    intake: count(["NEW", "INCOMPLETE"]),
    clarification: count(["PLANNED", "CALL_READY", "IN_CALL", "PROFILE_READY"]),
    interview: count(["INVITED", "INTERVIEW_SCHEDULED", "INTERVIEW_DONE"]),
    offer: count(["OFFER_DRAFT", "OFFER_SENT", "OFFER_ACCEPTED"]),
    hired: count("HIRED"),
    rejected: count("REJECTED"),
    pooled: count("POOLED"),
    readyToDecide: count("PROFILE_READY"),
    openJobs: getState().jobs.filter((j) => j.status === "open").length,
  };
}

export function listEvents(candidateId: string): ActivityEvent[] {
  return getState().events.filter((e) => e.candidateId === candidateId);
}

export function listNotes(candidateId: string): InternalNote[] {
  return getState()
    .notes.filter((n) => n.candidateId === candidateId)
    .map((note) => ({
      id: note.id,
      body: note.body,
      authorId: note.authorId,
      createdAt: note.createdAt,
    }));
}

export function addNote(candidateId: string, body: string, authorId = "hr.demo") {
  const state = getState();
  const note: InternalNote & { candidateId: string } = {
    id: `note-${Date.now()}`,
    candidateId,
    body,
    authorId,
    createdAt: nowIso(),
  };
  state.notes.push(note);
  pushEvent(
    candidateId,
    "note.added",
    { noteId: note.id, visibility: "internal" },
    "human",
    authorId,
  );
  return note;
}

export function acknowledgeOpenPoints(candidateId: string, actorId = "hr.demo") {
  const state = getState();
  state.openPointAck[candidateId] = { acknowledgedAt: nowIso(), actorId };
  pushEvent(
    candidateId,
    "open_points.acknowledged",
    { at: state.openPointAck[candidateId].acknowledgedAt },
    "human",
    actorId,
  );
  return state.openPointAck[candidateId];
}

export function getOpenPointAck(candidateId: string) {
  return getState().openPointAck[candidateId] ?? null;
}

export function intakeApplication(payload: IntakePayload): Candidate {
  const state = getState();
  const job = state.jobs.find((j) => j.id === payload.jobId);
  if (!job) throw new Error("job_not_found");
  if (!payload.fullName.trim() || !payload.email.trim()) {
    throw new Error("invalid_intake");
  }

  const slug = slugify(payload.fullName);
  const dup = state.candidates.find(
    (c) => c.email.toLowerCase() === payload.email.trim().toLowerCase(),
  );
  const id = `cand-${Date.now().toString(36)}`;
  const candidate: Candidate = {
    id,
    slug: `${slug}_${id.slice(-4)}`,
    fullName: payload.fullName.trim(),
    email: payload.email.trim().toLowerCase(),
    phone: payload.phone?.trim(),
    status: payload.incomplete ? "INCOMPLETE" : "NEW",
    roleTitle: job.title,
    company: job.company,
    jobId: job.id,
    requirementsVersionId: job.requirementsVersionId,
    source: payload.source || "Direct apply",
    appliedAt: nowIso(),
    assigneeId: null,
    highlights: payload.incomplete
      ? ["Unvollständig - Dokumente fehlen"]
      : ["Neu eingegangen"],
    planQuestions: [],
    preprocessingHint: payload.incomplete
      ? undefined
      : `Needs preprocessing: python -m tools.agent_task cv ${payload.cvFileName ?? "upload.pdf"}`,
    cvFileName: payload.cvFileName ?? "upload.pdf",
    duplicateClusterId: dup ? `dup-${dup.slug}` : null,
    profile: undefined,
    decision: null,
    decisionRecord: null,
    updatedAt: nowIso(),
  };
  state.candidates.unshift(candidate);
  pushEvent(candidate.id, "application.intake", {
    jobId: job.id,
    incomplete: Boolean(payload.incomplete),
    duplicateOf: dup?.id ?? null,
  });
  pushEvent(candidate.id, "case.created", { jobId: job.id });
  return { ...candidate };
}

export function completeIncomplete(id: string): Candidate {
  const state = getState();
  const idx = state.candidates.findIndex((c) => c.id === id || c.slug === id);
  if (idx < 0) throw new Error("not_found");
  if (state.candidates[idx].status !== "INCOMPLETE") {
    return { ...state.candidates[idx] };
  }
  setStatus(idx, "NEW", "hr.demo");
  state.candidates[idx] = {
    ...state.candidates[idx],
    preprocessingHint: `Needs preprocessing: python -m tools.agent_task cv ${state.candidates[idx].cvFileName ?? "upload.pdf"}`,
    highlights: ["Dokumente ergänzt - bereit zur Vorverarbeitung"],
  };
  return { ...state.candidates[idx] };
}

export function holdCandidate(id: string): Candidate {
  const state = getState();
  const idx = state.candidates.findIndex((c) => c.id === id || c.slug === id);
  if (idx < 0) throw new Error("not_found");
  setStatus(idx, "ON_HOLD", "hr.demo");
  return { ...state.candidates[idx] };
}

export function reloadNewCandidate(id: string): Candidate {
  const state = getState();
  const idx = state.candidates.findIndex((c) => c.id === id || c.slug === id);
  if (idx < 0) throw new Error("not_found");
  const current = state.candidates[idx];
  if (current.status !== "NEW" && current.status !== "INCOMPLETE") {
    return { ...current };
  }

  const planned: Candidate = {
    ...current,
    status: "PLANNED",
    assigneeId: current.assigneeId ?? "hr.demo",
    preprocessingHint: undefined,
    planQuestions: [
      {
        id: "R6",
        text: "Where have you used the core skill in a real project?",
        language: "en",
        source: "requirement",
        requirementId: "R6",
        maxSeconds: 45,
      },
      {
        id: "L1",
        text: "What is your earliest start date?",
        language: "en",
        source: "logistics",
        maxSeconds: 30,
      },
    ],
    highlights: ["Vorverarbeitung abgeschlossen (Sample)", "Gesprächsplan bereit"],
    updatedAt: nowIso(),
  };
  state.candidates[idx] = planned;
  pushEvent(planned.id, "preprocessing.reloaded", {
    from: current.status,
    to: "PLANNED",
  });
  pushEvent(planned.id, "plan.published", {
    questionCount: planned.planQuestions.length,
  });
  pushEvent(planned.id, "case.status_changed", {
    from: current.status,
    to: "PLANNED",
  });
  return { ...planned };
}

export function createCall(
  candidateId: string,
  opts: CreateCallRequest = {},
): CallSession {
  const state = getState();
  const idx = state.candidates.findIndex(
    (c) => c.id === candidateId || c.slug === candidateId,
  );
  if (idx < 0) throw new Error("not_found");
  const candidate = state.candidates[idx];
  if (candidate.status === "NEW" || candidate.status === "INCOMPLETE") {
    throw new Error("not_planned");
  }
  if (candidate.status === "IN_CALL") throw new Error("already_in_call");

  const pref = opts.providerPreference ?? "auto";
  // Sample runtime always stubs; real Mazed/text comes from NEXT_PUBLIC_API_BASE backend.
  const provider: CallSession["provider"] =
    pref === "mazed" ? "stub" : pref === "text" ? "stub" : "stub";

  const callId = `call-${Date.now()}`;
  const token = `tok-${candidate.id}-${Date.now().toString(36)}`;
  const session: CallSession & { mockStep: number; createdAtMs: number } = {
    callId,
    candidateId: candidate.id,
    token,
    provider,
    fallbackFrom: null,
    status: "waiting",
    candidateCallUrl: `/call-demo/${token}`,
    message: `Anruf-Link bereit (Sample-Mock). Preference ${pref}. Kandidat: ${candidate.fullName}.`,
    startedAt: null,
    endedAt: null,
    finishReason: null,
    planProgress: {
      current: 0,
      total: Math.max(candidate.planQuestions.length, 1),
    },
    candidateConnected: false,
    mockStep: 0,
    createdAtMs: Date.now(),
  };
  state.calls[callId] = session;
  state.candidates[idx] = {
    ...candidate,
    status: "CALL_READY",
    activeCallId: callId,
    callUrl: session.candidateCallUrl,
    updatedAt: nowIso(),
  };
  pushEvent(candidate.id, "call.session_created", {
    callId,
    provider: "stub",
  });
  pushEvent(candidate.id, "case.status_changed", {
    from: candidate.status,
    to: "CALL_READY",
  });
  return stripCall(session);
}

function stripCall(
  call: CallSession & { mockStep?: number; createdAtMs?: number },
): CallSession {
  const rest: CallSession & { mockStep?: number; createdAtMs?: number } = { ...call };
  delete rest.mockStep;
  delete rest.createdAtMs;
  return rest;
}

function advanceMockCall(
  call: CallSession & { mockStep: number; createdAtMs: number },
): CallSession & { mockStep: number; createdAtMs: number } {
  const elapsed = Date.now() - call.createdAtMs;
  const state = getState();
  const idx = state.candidates.findIndex((c) => c.id === call.candidateId);
  if (idx < 0) return call;

  if (elapsed > 2000 && call.status === "waiting") {
    call.status = "in_progress";
    call.startedAt = nowIso();
    call.candidateConnected = true;
    call.planProgress = { current: 1, total: call.planProgress?.total ?? 1 };
    call.message = "Gespräch läuft (Sample-Mock).";
    state.candidates[idx] = {
      ...state.candidates[idx],
      status: "IN_CALL",
      updatedAt: nowIso(),
    };
    pushEvent(call.candidateId, "call.started", { callId: call.callId });
    pushEvent(call.candidateId, "case.status_changed", {
      from: "CALL_READY",
      to: "IN_CALL",
    });
  } else if (elapsed > 6000 && call.status === "in_progress") {
    call.status = "processing";
    call.planProgress = {
      current: call.planProgress?.total ?? 1,
      total: call.planProgress?.total ?? 1,
    };
    call.message = "Profil wird erstellt…";
  } else if (elapsed > 9000 && call.status === "processing") {
    call.status = "completed";
    call.endedAt = nowIso();
    call.finishReason = "completed";
    call.message = "Profil aktualisiert.";
    const base = state.candidates[idx];
    const sofiaLike = state.candidates.find((c) => c.id === "cand-sofia");
    const profile =
      base.profile ??
      (sofiaLike?.profile
        ? {
            ...structuredClone(sofiaLike.profile),
            version: `profile-${base.slug}-v1`,
            source: "sample" as const,
          }
        : undefined);
    state.candidates[idx] = {
      ...base,
      status: "PROFILE_READY",
      activeCallId: call.callId,
      profile,
      updatedAt: nowIso(),
    };
    pushEvent(call.candidateId, "call.ended", {
      callId: call.callId,
      outcome: "completed",
    });
    pushEvent(call.candidateId, "profile.published", {
      profileVersion: profile?.version ?? null,
      openPointsCount: profile?.openPoints.length ?? 0,
    });
    pushEvent(call.candidateId, "case.status_changed", {
      from: "IN_CALL",
      to: "PROFILE_READY",
    });
  } else if (call.status === "in_progress" && call.planProgress) {
    const step = Math.min(
      call.planProgress.total,
      1 + Math.floor((elapsed - 2000) / 1500),
    );
    call.planProgress = { ...call.planProgress, current: step };
  }

  return call;
}

export function getCall(callId: string): CallSession | undefined {
  const state = getState();
  const call = state.calls[callId];
  if (!call) return undefined;
  state.calls[callId] = advanceMockCall(call);
  return stripCall(state.calls[callId]);
}

export function recordDecision(
  candidateId: string,
  input: {
    decision: "invite" | "reject" | "pool";
    note?: string;
    reasonCodes: string[];
    overrideOpenPoints?: boolean;
    overrideReason?: string;
    decidedBy?: string;
    sendCommunication?: boolean;
  },
): Candidate {
  const state = getState();
  const idx = state.candidates.findIndex(
    (c) => c.id === candidateId || c.slug === candidateId,
  );
  if (idx < 0) throw new Error("not_found");
  const current = state.candidates[idx];
  if (current.status === "IN_CALL") throw new Error("in_call");
  if (current.status !== "PROFILE_READY") throw new Error("not_ready");

  const openMust = (current.profile?.requirements ?? []).filter(
    (r) => r.kind === "must" && r.status === "not_discussed",
  );
  const openPoints = current.profile?.openPoints ?? [];
  const needsOverride = openMust.length > 0 || openPoints.length > 0;
  if (
    (input.decision === "invite" || input.decision === "pool") &&
    needsOverride &&
    !input.overrideOpenPoints
  ) {
    throw new Error("open_points_block");
  }
  if (
    (input.decision === "reject" || input.decision === "pool") &&
    (!input.reasonCodes || input.reasonCodes.length === 0)
  ) {
    throw new Error("reason_required");
  }

  const decidedBy = input.decidedBy ?? "hr.demo";
  const record: DecisionRecord = {
    decision: input.decision,
    decisionNote: input.note,
    reasonCodes: input.reasonCodes,
    profileVersionAtDecision: current.profile?.version ?? "none",
    overrideOpenPoints: Boolean(input.overrideOpenPoints),
    overrideReason: input.overrideReason,
    decidedBy,
    decidedAt: nowIso(),
  };

  const nextStatus: CandidateStatus =
    input.decision === "invite"
      ? "INVITED"
      : input.decision === "pool"
        ? "POOLED"
        : "REJECTED";

  const updated: Candidate = {
    ...current,
    status: nextStatus,
    decision: input.decision,
    decisionNote: input.note,
    decisionRecord: record,
    updatedAt: nowIso(),
  };
  state.candidates[idx] = updated;
  pushEvent(
    current.id,
    "decision.recorded",
    {
      decision: input.decision,
      reasonCodes: input.reasonCodes,
      profileVersion: record.profileVersionAtDecision,
      override: record.overrideOpenPoints,
    },
    "human",
    decidedBy,
  );
  pushEvent(
    current.id,
    "case.status_changed",
    { from: current.status, to: nextStatus },
    "human",
    decidedBy,
  );

  if (input.sendCommunication !== false) {
    const templateId =
      input.decision === "invite"
        ? "invite_interview"
        : input.decision === "pool"
          ? "pool_notice"
          : "reject_screening";
    sendCommunication(current.id, templateId, decidedBy);
  }

  return { ...updated };
}

export function listMessages(candidateId: string): CommMessage[] {
  return getState().messages.filter((m) => m.candidateId === candidateId);
}

export function sendCommunication(
  candidateId: string,
  templateId: string,
  actorId = "hr.demo",
): CommMessage {
  const state = getState();
  const candidate = state.candidates.find(
    (c) => c.id === candidateId || c.slug === candidateId,
  );
  if (!candidate) throw new Error("not_found");
  const template =
    COMM_TEMPLATES.find((t) => t.id === templateId) ?? COMM_TEMPLATES[0];
  const fill = (s: string) =>
    s
      .replaceAll("{{name}}", candidate.fullName)
      .replaceAll("{{job}}", candidate.roleTitle);
  const message: CommMessage = {
    id: `msg-${Date.now()}`,
    candidateId: candidate.id,
    channel: "email",
    templateId: template.id,
    subject: fill(template.subject),
    body: fill(template.body),
    status: "sent_stub",
    createdAt: nowIso(),
    sentAt: nowIso(),
  };
  state.messages.unshift(message);
  pushEvent(
    candidate.id,
    "communication.sent",
    { messageId: message.id, templateId, status: "sent_stub" },
    "human",
    actorId,
  );
  return message;
}

export function listInterviews(candidateId: string): InterviewRound[] {
  return getState().interviews.filter((i) => i.candidateId === candidateId);
}

export function scheduleInterview(
  candidateId: string,
  input: { scheduledAt: string; location?: string; interviewers?: string[] },
): InterviewRound {
  const state = getState();
  const idx = state.candidates.findIndex(
    (c) => c.id === candidateId || c.slug === candidateId,
  );
  if (idx < 0) throw new Error("not_found");
  const current = state.candidates[idx];
  if (
    current.status !== "INVITED" &&
    current.status !== "INTERVIEW_SCHEDULED" &&
    current.status !== "INTERVIEW_DONE"
  ) {
    throw new Error("not_invited");
  }
  const round: InterviewRound = {
    id: `int-${Date.now()}`,
    candidateId: current.id,
    scheduledAt: input.scheduledAt,
    location: input.location ?? "Wien / Video",
    interviewers: input.interviewers ?? ["hm.demo", "hr.demo"],
    status: "planned",
    updatedAt: nowIso(),
  };
  state.interviews.unshift(round);
  setStatus(idx, "INTERVIEW_SCHEDULED", "hr.demo");
  pushEvent(
    current.id,
    "interview.scheduled",
    { interviewId: round.id, scheduledAt: round.scheduledAt },
    "human",
    "hr.demo",
  );
  return round;
}

export function completeInterview(
  candidateId: string,
  input: {
    interviewId: string;
    outcome: "proceed" | "reject" | "pool" | "undecided";
    notes?: string;
  },
): InterviewRound {
  const state = getState();
  const idx = state.candidates.findIndex(
    (c) => c.id === candidateId || c.slug === candidateId,
  );
  if (idx < 0) throw new Error("not_found");
  const roundIdx = state.interviews.findIndex((i) => i.id === input.interviewId);
  if (roundIdx < 0) throw new Error("interview_not_found");
  const round: InterviewRound = {
    ...state.interviews[roundIdx],
    status: "done",
    outcome: input.outcome,
    notes: input.notes,
    updatedAt: nowIso(),
  };
  state.interviews[roundIdx] = round;
  setStatus(idx, "INTERVIEW_DONE", "hr.demo");
  if (input.outcome === "proceed") {
    setStatus(idx, "OFFER_DRAFT", "hr.demo");
    upsertOffer(state.candidates[idx].id);
  } else if (input.outcome === "reject") {
    setStatus(idx, "REJECTED", "hr.demo");
  } else if (input.outcome === "pool") {
    setStatus(idx, "POOLED", "hr.demo");
  }
  pushEvent(
    state.candidates[idx].id,
    "interview.completed",
    { interviewId: round.id, outcome: input.outcome },
    "human",
    "hr.demo",
  );
  return round;
}

function upsertOffer(candidateId: string): OfferPackage {
  const state = getState();
  const existing = state.offers.find((o) => o.candidateId === candidateId);
  if (existing) return existing;
  const candidate = state.candidates.find((c) => c.id === candidateId)!;
  const offer: OfferPackage = {
    id: `offer-${Date.now()}`,
    candidateId,
    title: candidate.roleTitle,
    salaryText: "nach Vereinbarung (Sample)",
    startDate: candidate.profile?.logistics?.earliestStartDate,
    status: "draft",
    updatedAt: nowIso(),
  };
  state.offers.unshift(offer);
  pushEvent(candidateId, "offer.updated", { offerId: offer.id, status: "draft" });
  return offer;
}

export function getOffer(candidateId: string): OfferPackage | null {
  return (
    getState().offers.find((o) => o.candidateId === candidateId) ?? null
  );
}

export function updateOffer(
  candidateId: string,
  action: "send" | "accept" | "decline" | "hire",
): { candidate: Candidate; offer: OfferPackage } {
  const state = getState();
  const idx = state.candidates.findIndex(
    (c) => c.id === candidateId || c.slug === candidateId,
  );
  if (idx < 0) throw new Error("not_found");
  let offer = getOffer(state.candidates[idx].id);
  if (!offer) offer = upsertOffer(state.candidates[idx].id);

  if (action === "send") {
    offer = { ...offer, status: "sent", updatedAt: nowIso() };
    setStatus(idx, "OFFER_SENT", "hr.demo");
    sendCommunication(state.candidates[idx].id, "offer_sent");
  } else if (action === "accept") {
    offer = { ...offer, status: "accepted", updatedAt: nowIso() };
    setStatus(idx, "OFFER_ACCEPTED", "hr.demo");
  } else if (action === "decline") {
    offer = { ...offer, status: "declined", updatedAt: nowIso() };
    setStatus(idx, "OFFER_DECLINED", "hr.demo");
  } else if (action === "hire") {
    offer = { ...offer, status: "accepted", updatedAt: nowIso() };
    state.candidates[idx] = {
      ...state.candidates[idx],
      startDate:
        offer.startDate ??
        state.candidates[idx].profile?.logistics?.earliestStartDate ??
        "2027-02-01",
    };
    setStatus(idx, "HIRED", "hr.demo");
    pushEvent(
      state.candidates[idx].id,
      "hire.completed",
      { startDate: state.candidates[idx].startDate },
      "human",
      "hr.demo",
    );
  }

  const oIdx = state.offers.findIndex((o) => o.id === offer!.id);
  state.offers[oIdx] = offer;
  pushEvent(
    state.candidates[idx].id,
    "offer.updated",
    { offerId: offer.id, status: offer.status, action },
    "human",
    "hr.demo",
  );
  return { candidate: { ...state.candidates[idx] }, offer };
}

export function applyCallEvent(payload: CallEventPayload): CallSession {
  const state = getState();
  const safeCallUrl =
    safeHttpUrl(payload.candidateCallUrl) ??
    `/call-demo/tok-agent-${payload.callId}`;

  let call = state.calls[payload.callId];
  if (!call) {
    call = {
      callId: payload.callId,
      candidateId: payload.candidateId,
      token: `tok-agent-${payload.callId}`,
      provider: payload.provider ?? "mazed",
      fallbackFrom: null,
      status: payload.status,
      candidateCallUrl: safeCallUrl,
      message: payload.message ?? `Agent status: ${payload.status}`,
      startedAt:
        payload.status === "in_progress" || payload.status === "processing"
          ? nowIso()
          : null,
      endedAt: ["completed", "failed", "no_consent", "abandoned"].includes(
        payload.status,
      )
        ? nowIso()
        : null,
      finishReason: payload.finishReason ?? null,
      planProgress: payload.planProgress ?? null,
      candidateConnected: Boolean(payload.candidateConnected),
      mockStep: 99,
      createdAtMs: Date.now(),
    };
    state.calls[payload.callId] = call;
  } else {
    call = {
      ...call,
      status: payload.status,
      message: payload.message ?? call.message,
      planProgress:
        payload.planProgress !== undefined
          ? payload.planProgress
          : call.planProgress,
      candidateConnected:
        payload.candidateConnected !== undefined
          ? payload.candidateConnected
          : call.candidateConnected,
      finishReason:
        payload.finishReason !== undefined
          ? payload.finishReason
          : call.finishReason,
      provider: payload.provider ?? call.provider,
      candidateCallUrl: payload.candidateCallUrl
        ? safeCallUrl
        : call.candidateCallUrl,
      startedAt:
        call.startedAt ??
        (payload.status === "in_progress" ? nowIso() : call.startedAt),
      endedAt: ["completed", "failed", "no_consent", "abandoned"].includes(
        payload.status,
      )
        ? (call.endedAt ?? nowIso())
        : call.endedAt,
      mockStep: 99,
    };
    state.calls[payload.callId] = call;
  }

  const idx = state.candidates.findIndex(
    (c) => c.id === payload.candidateId || c.slug === payload.candidateId,
  );
  if (idx >= 0) {
    const from = state.candidates[idx].status;
    let to: CandidateStatus = from;
    if (payload.status === "waiting" || payload.status === "created") {
      to = "CALL_READY";
    } else if (
      payload.status === "connecting" ||
      payload.status === "in_progress" ||
      payload.status === "processing"
    ) {
      to = "IN_CALL";
    } else if (payload.status === "completed") {
      to = state.candidates[idx].profile ? "PROFILE_READY" : "IN_CALL";
    }
    state.candidates[idx] = {
      ...state.candidates[idx],
      status: to,
      activeCallId: payload.callId,
      callUrl: call.candidateCallUrl,
      updatedAt: nowIso(),
    };
    if (from !== to) {
      pushEvent(
        state.candidates[idx].id,
        "case.status_changed",
        { from, to, via: "agent.call-events" },
        "agent",
        "call-engine",
      );
    }
    if (payload.status === "in_progress" && from !== "IN_CALL") {
      pushEvent(
        state.candidates[idx].id,
        "call.started",
        { callId: payload.callId },
        "agent",
        "call-engine",
      );
    }
    if (
      payload.status === "completed" ||
      payload.status === "failed" ||
      payload.status === "abandoned" ||
      payload.status === "no_consent"
    ) {
      pushEvent(
        state.candidates[idx].id,
        "call.ended",
        {
          callId: payload.callId,
          outcome: payload.status,
          finishReason: payload.finishReason,
        },
        "agent",
        "call-engine",
      );
    }
  }

  return stripCall(call);
}

export function publishAgentProfile(
  payload: ProfilePublishPayload,
): Candidate {
  const state = getState();
  const idx = state.candidates.findIndex(
    (c) => c.id === payload.candidateId || c.slug === payload.candidateId,
  );
  if (idx < 0) throw new Error("not_found");

  const profile: CandidateProfile = structuredClone(payload.profile);
  const nextStatus = payload.status ?? "PROFILE_READY";
  const from = state.candidates[idx].status;
  state.candidates[idx] = {
    ...state.candidates[idx],
    profile,
    status: nextStatus,
    activeCallId: payload.callId ?? state.candidates[idx].activeCallId,
    updatedAt: nowIso(),
  };
  pushEvent(
    state.candidates[idx].id,
    "profile.published",
    {
      profileVersion: profile.version,
      openPointsCount: profile.openPoints.length,
      callId: payload.callId ?? null,
      via: "agent.profile",
    },
    "agent",
    "call-engine",
  );
  if (from !== nextStatus) {
    pushEvent(
      state.candidates[idx].id,
      "case.status_changed",
      { from, to: nextStatus, via: "agent.profile" },
      "agent",
      "call-engine",
    );
  }
  if (payload.callId && state.calls[payload.callId]) {
    state.calls[payload.callId] = {
      ...state.calls[payload.callId],
      status: "completed",
      endedAt: state.calls[payload.callId].endedAt ?? nowIso(),
      finishReason: "completed",
      message: "Profil vom Agent veröffentlicht.",
      mockStep: 99,
    };
  }
  return { ...state.candidates[idx], profile: structuredClone(profile) };
}

export function neighbors(candidateId: string): {
  prevId: string | null;
  nextId: string | null;
} {
  const list = getState().candidates;
  const idx = list.findIndex((c) => c.id === candidateId || c.slug === candidateId);
  if (idx < 0) return { prevId: null, nextId: null };
  return {
    prevId: idx > 0 ? list[idx - 1].id : null,
    nextId: idx < list.length - 1 ? list[idx + 1].id : null,
  };
}

export function resetRuntime() {
  globalForRuntime.__followUpRuntime = {
    jobs: structuredClone(JOBS),
    candidates: cloneCandidates(),
    events: structuredClone(SEED_EVENTS),
    notes: [],
    messages: structuredClone(SEED_MESSAGES),
    interviews: structuredClone(SEED_INTERVIEWS),
    offers: structuredClone(SEED_OFFERS),
    calls: {},
    openPointAck: {},
  };
}
