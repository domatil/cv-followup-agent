/** Shared contract with the call agent backend (P1/P2). Extend, don't break. */

export type CandidateStatus =
  | "NEW"
  | "INCOMPLETE"
  | "ON_HOLD"
  | "PLANNED"
  | "CALL_READY"
  | "IN_CALL"
  | "PROFILE_READY"
  | "INVITED"
  | "REJECTED"
  | "POOLED"
  | "INTERVIEW_SCHEDULED"
  | "INTERVIEW_DONE"
  | "OFFER_DRAFT"
  | "OFFER_SENT"
  | "OFFER_ACCEPTED"
  | "OFFER_DECLINED"
  | "HIRED"
  | "WITHDRAWN";

export type RequirementStatus =
  | "confirmed"
  | "clarified"
  | "differs_from_cv"
  | "not_discussed";

export type RequirementKind = "must" | "nice";

export type Decision = "invite" | "reject" | "pool" | null;

export type CallSessionStatus =
  | "created"
  | "waiting"
  | "connecting"
  | "in_progress"
  | "processing"
  | "completed"
  | "failed"
  | "no_consent"
  | "abandoned";

export type Quote = {
  text: string;
  turnId: string;
  source?: "cv" | "call" | "form";
  sourceLocator?: string;
};

export type RequirementRow = {
  id: string;
  label: string;
  kind: RequirementKind;
  status: RequirementStatus;
  cvNote?: string;
  facts: string[];
  quotes: Quote[];
};

export type CvDifference = {
  requirementId?: string;
  topic: string;
  cvSays: string;
  candidateSaid: string;
  quote: string;
  quoteTurnId?: string | null;
};

export type Logistics = {
  earliestStartText?: string;
  earliestStartDate?: string;
  hoursPerWeek?: number;
  workFormatNote?: string;
};

export type PlanQuestion = {
  id: string;
  text: string;
  language: "de" | "en";
  source:
    | "requirement"
    | "gap"
    | "vague_claim"
    | "inconsistency"
    | "logistics"
    | "language_check";
  requirementId?: string;
  maxSeconds: number;
};

export type ClarifiedFact = {
  questionId: string;
  questionText: string;
  answerText: string;
};

export type CandidateProfile = {
  source: "rules" | "grok_build" | "sample";
  version: string;
  requirements: RequirementRow[];
  gapsClarified: { id: string; explanation: string; quotes?: Quote[] }[];
  differencesFromCv: CvDifference[];
  logistics?: Logistics;
  openPoints: string[];
  languagesUsedInCall: string[];
  clarifiedFacts?: ClarifiedFact[];
};

export type DecisionRecord = {
  decision: Exclude<Decision, null>;
  decisionNote?: string;
  reasonCodes: string[];
  profileVersionAtDecision: string;
  overrideOpenPoints: boolean;
  overrideReason?: string;
  decidedBy: string;
  decidedAt: string;
};

export type InternalNote = {
  id: string;
  body: string;
  authorId: string;
  createdAt: string;
};

export type CommChannel = "email" | "sms" | "internal";

export type CommMessage = {
  id: string;
  candidateId: string;
  channel: CommChannel;
  templateId: string;
  subject: string;
  body: string;
  status: "draft" | "queued" | "sent_stub" | "failed";
  createdAt: string;
  sentAt?: string;
};

export type InterviewRound = {
  id: string;
  candidateId: string;
  scheduledAt?: string;
  location?: string;
  interviewers: string[];
  status: "planned" | "done" | "cancelled";
  outcome?: "proceed" | "reject" | "pool" | "undecided";
  notes?: string;
  updatedAt: string;
};

export type OfferPackage = {
  id: string;
  candidateId: string;
  title: string;
  salaryText: string;
  startDate?: string;
  status: "draft" | "sent" | "accepted" | "declined";
  updatedAt: string;
};

export type ActivityEventType =
  | "case.created"
  | "case.status_changed"
  | "plan.published"
  | "call.session_created"
  | "call.started"
  | "call.ended"
  | "profile.published"
  | "profile.viewed"
  | "decision.recorded"
  | "note.added"
  | "case.assigned"
  | "open_points.acknowledged"
  | "preprocessing.reloaded"
  | "application.intake"
  | "communication.sent"
  | "interview.scheduled"
  | "interview.completed"
  | "offer.updated"
  | "hire.completed";

export type ActivityEvent = {
  eventId: string;
  occurredAt: string;
  candidateId: string;
  actorType: "human" | "system" | "agent";
  actorId: string;
  eventType: ActivityEventType;
  payload: Record<string, unknown>;
};

export type RequirementCoverage = {
  requirementId: string;
  cvStatus: "confirmed" | "unclear" | "missing";
  coverage: string;
  note?: string;
};

export type TranscriptTurn = {
  turnId: string;
  speaker: string;
  text: string;
  lang?: string | null;
};

export type CvAnalysis = {
  experience: { id?: string; company: string; role: string; start?: string | null; end?: string | null; description?: string }[];
  education: { id?: string; institution: string; degree: string; field?: string | null; start?: string | null; end?: string | null }[];
  skills: { name: string; context?: string | null }[];
  languages: { language: string; level?: string | null }[];
  gaps: { id: string; start: string; end: string; months: number }[];
  vagueClaims: { id: string; text: string; whyUnclear: string }[];
  inconsistencies: { id: string; description: string }[];
};

export type Candidate = {
  id: string;
  slug: string;
  fullName: string;
  email: string;
  phone?: string;
  status: CandidateStatus;
  roleTitle: string;
  company: string;
  jobId: string;
  requirementsVersionId: string;
  source: string;
  appliedAt: string;
  assigneeId: string | null;
  highlights: string[];
  planQuestions: PlanQuestion[];
  requirementCoverage?: RequirementCoverage[];
  preprocessingHint?: string;
  activeCallId?: string | null;
  callUrl?: string | null;
  langfuseUrl?: string | null;
  langfuseUrls?: {
    cv?: string | null;
    plan?: string | null;
    call?: string | null;
    profile?: string | null;
  };
  duplicateClusterId?: string | null;
  cvFileName?: string;
  hasCv?: boolean;
  germanSegmentInCall?: boolean;
  differsFromCv?: boolean;
  transcript?: TranscriptTurn[];
  profile?: CandidateProfile;
  /** CV facts before any call (backend mode). */
  cvAnalysis?: CvAnalysis | null;
  /** Why no call link can be created yet (no CV analysis or no questions), null when ready. */
  callBlocker?: string | null;
  /** When HR acknowledged the open points (survives reloads). */
  openPointsAckAt?: string | null;
  /** Who prepared the CV analysis and plan: precomputed by Grok Build or automatic rules. */
  analysisSource?: "grok_build" | "rules" | "ai_api" | null;
  decision: Decision;
  decisionRecord?: DecisionRecord | null;
  decisionNote?: string;
  startDate?: string;
  updatedAt: string;
};

export type JobPosting = {
  id: string;
  company: string;
  title: string;
  location: string;
  hoursPerWeek: number;
  startWindow: string;
  languages: string[];
  mustHave: string[];
  niceToHave: string[];
  requirementsVersionId: string;
  hiringOwner: string;
  status: "draft" | "open" | "closed";
  headcount: number;
  createdAt: string;
  langfuseUrl?: string | null;
};

export type CallSession = {
  callId: string;
  candidateId: string;
  token: string;
  provider: "mazed" | "text" | "stub";
  fallbackFrom?: "mazed" | null;
  status: CallSessionStatus;
  candidateCallUrl: string;
  message: string;
  startedAt?: string | null;
  endedAt?: string | null;
  finishReason?: string | null;
  planProgress?: { current: number; total: number } | null;
  candidateConnected?: boolean;
  /** Prepared candidate email with the call link (stub, HR sends it). */
  invitation?: CallInvitation;
};

export type CallInvitation = {
  to: string;
  subject: string;
  body: string;
  messageId: string;
};

export type IntakePayload = {
  fullName: string;
  email: string;
  phone?: string;
  jobId: string;
  source: string;
  cvFileName?: string;
  incomplete?: boolean;
};

/** Agent → Terminal: call lifecycle push (optional reverse seam). */
export type CallEventPayload = {
  callId: string;
  candidateId: string;
  status: CallSessionStatus;
  message?: string;
  planProgress?: { current: number; total: number } | null;
  candidateConnected?: boolean;
  finishReason?: string | null;
  provider?: CallSession["provider"];
  candidateCallUrl?: string;
};

/** Agent → Terminal: publish facts profile after call. */
export type ProfilePublishPayload = {
  candidateId: string;
  callId?: string;
  profile: CandidateProfile;
  status?: Extract<CandidateStatus, "PROFILE_READY" | "PLANNED">;
};

export type CreateCallRequest = {
  allowFallback?: boolean;
  providerPreference?: "auto" | "mazed" | "text";
};

export const REJECT_REASON_CODES = [
  { code: "requirements_gap", label: "Anforderungen nicht belegt" },
  { code: "logistics_mismatch", label: "Logistik passt nicht" },
  { code: "cv_inconsistency", label: "Abweichung vom CV ungeklärt" },
  { code: "incomplete_followup", label: "Follow-up unvollständig" },
  { code: "interview_outcome", label: "Nach Interview: nicht weiter" },
  { code: "other", label: "Sonstiges" },
] as const;

export const INVITE_REASON_CODES = [
  { code: "facts_cleared", label: "Offene Punkte geklärt" },
  { code: "logistics_ok", label: "Logistik passt" },
  { code: "proceed_interview", label: "Weiter zum Interview" },
] as const;

export const POOL_REASON_CODES = [
  { code: "timing", label: "Timing passt nicht" },
  { code: "role_filled", label: "Stelle besetzt / Pause" },
  { code: "review_later", label: "Später erneut prüfen" },
] as const;

export const COMM_TEMPLATES = [
  {
    id: "invite_interview",
    label: "Einladung Interview",
    subject: "Einladung zum Gespräch - {{job}}",
    body: "Guten Tag {{name}},\n\nwir laden Sie zum Gespräch für {{job}} ein.\n\nMit freundlichen Grüßen\nHR",
  },
  {
    id: "reject_screening",
    label: "Absage nach Sichtung",
    subject: "Ihre Bewerbung - {{job}}",
    body: "Guten Tag {{name}},\n\nvielen Dank für Ihre Bewerbung. Wir gehen diesmal nicht weiter.\n\nMit freundlichen Grüßen\nHR",
  },
  {
    id: "pool_notice",
    label: "Talentpool",
    subject: "Ihre Bewerbung - {{job}}",
    body: "Guten Tag {{name}},\n\nvielen Dank für Ihre Bewerbung als {{job}}. Wir würden Ihre Unterlagen gerne in unserem Talentpool behalten und uns melden, wenn sich eine neue Möglichkeit ergibt. Wenn Sie das nicht möchten, antworten Sie bitte kurz auf diese Nachricht, dann löschen wir Ihre Daten.\n\nMit freundlichen Grüßen\nHR",
  },
  {
    id: "offer_sent",
    label: "Angebot",
    subject: "Angebot - {{job}}",
    body: "Guten Tag {{name}},\n\nanbei unser Angebot für {{job}}.\n\nMit freundlichen Grüßen\nHR",
  },
] as const;
