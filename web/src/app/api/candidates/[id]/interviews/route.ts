import {
  completeInterview,
  listInterviews,
  scheduleInterview,
} from "@/lib/runtime";
import { refuseCrossSiteWrite } from "@/lib/request-guard";
import { privateJson, refuseUnauthenticated } from "@/lib/session";

export async function GET(
  request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const unauthorized = await refuseUnauthenticated(request);
  if (unauthorized) return unauthorized;

  const { id } = await context.params;
  return privateJson(listInterviews(id));
}

export async function POST(
  request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const unauthorized = await refuseUnauthenticated(request);
  if (unauthorized) return unauthorized;

  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  const { id } = await context.params;
  let body: { scheduledAt?: string; location?: string } = {};
  try {
    body = (await request.json()) as typeof body;
  } catch {
    return privateJson({ error: "Invalid JSON" }, { status: 400 });
  }
  if (!body.scheduledAt) {
    return privateJson({ error: "scheduledAt required" }, { status: 400 });
  }
  try {
    return privateJson(
      scheduleInterview(id, {
        scheduledAt: body.scheduledAt,
        location: body.location,
      }),
    );
  } catch (err) {
    const code = err instanceof Error ? err.message : "error";
    if (code === "not_found") {
      return privateJson({ error: "Candidate not found" }, { status: 404 });
    }
    if (code === "not_invited") {
      return privateJson(
        { error: "Interview erst nach Einladung möglich." },
        { status: 409 },
      );
    }
    return privateJson({ error: "Schedule failed" }, { status: 500 });
  }
}

export async function PATCH(
  request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const unauthorized = await refuseUnauthenticated(request);
  if (unauthorized) return unauthorized;

  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  const { id } = await context.params;
  let body: {
    interviewId?: string;
    outcome?: "proceed" | "reject" | "pool" | "undecided";
    notes?: string;
  } = {};
  try {
    body = (await request.json()) as typeof body;
  } catch {
    return privateJson({ error: "Invalid JSON" }, { status: 400 });
  }
  if (!body.interviewId || !body.outcome) {
    return privateJson(
      { error: "interviewId and outcome required" },
      { status: 400 },
    );
  }
  try {
    return privateJson(
      completeInterview(id, {
        interviewId: body.interviewId,
        outcome: body.outcome,
        notes: body.notes,
      }),
    );
  } catch (err) {
    const code = err instanceof Error ? err.message : "error";
    if (code === "not_found" || code === "interview_not_found") {
      return privateJson({ error: "Not found" }, { status: 404 });
    }
    return privateJson({ error: "Update failed" }, { status: 500 });
  }
}
