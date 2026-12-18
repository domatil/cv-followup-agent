/** Machine-readable seam for P1/P2. Keep in sync with INTEGRATION.md. */

export const AGENT_SEAM_VERSION = "1.0.0";

export const CONTRACT_CATALOG = {
  version: AGENT_SEAM_VERSION,
  typesSource: "src/lib/types.ts",
  docs: "INTEGRATION.md",
  modes: {
    sample: "NEXT_PUBLIC_API_BASE empty → Terminal /api",
    backend: "NEXT_PUBLIC_API_BASE = FastAPI origin; same paths",
  },
  requiredEndpoints: [
    { method: "GET", path: "/candidates", response: "Candidate[]" },
    { method: "GET", path: "/candidates/{id}", response: "Candidate" },
    {
      method: "POST",
      path: "/candidates/{id}/reload",
      response: "Candidate",
      notes: "NEW → PLANNED + planQuestions",
    },
    {
      method: "POST",
      path: "/candidates/{id}/call",
      body: {
        allowFallback: "boolean?",
        providerPreference: '"auto"|"mazed"|"text"?',
      },
      response: "CallSession",
    },
    { method: "GET", path: "/calls/{callId}", response: "CallSession" },
    { method: "GET", path: "/candidates/{id}/events", response: "ActivityEvent[]" },
    { method: "GET", path: "/health", response: "{ ok: true }" },
  ],
  recommendedEndpoints: [
    { method: "POST", path: "/candidates/{id}/decide", response: "Candidate" },
    { method: "GET", path: "/candidates/{id}/notes", response: "InternalNote[]" },
    { method: "POST", path: "/candidates/{id}/notes", response: "InternalNote" },
    {
      method: "POST",
      path: "/candidates/{id}/ack-open-points",
      response: "{ acknowledgedAt, actorId }",
    },
    {
      method: "GET",
      path: "/candidates/{id}/neighbors",
      response: "{ prevId, nextId }",
    },
    { method: "GET", path: "/jobs", response: "JobPosting[]" },
    { method: "POST", path: "/intake", response: "Candidate" },
  ],
  terminalCallbacks: [
    {
      method: "POST",
      path: "/api/agent/call-events",
      header: "X-Agent-Secret",
      body: "CallEventPayload",
    },
    {
      method: "POST",
      path: "/api/agent/profile",
      header: "X-Agent-Secret",
      body: "ProfilePublishPayload",
    },
  ],
  callStatuses: [
    "created",
    "waiting",
    "connecting",
    "in_progress",
    "processing",
    "completed",
    "failed",
    "no_consent",
    "abandoned",
  ],
  hardRules: [
    "No fit/score/rating/recommendation fields",
    "No tone/emotion analysis",
    "No protected-topic content",
  ],
} as const;
