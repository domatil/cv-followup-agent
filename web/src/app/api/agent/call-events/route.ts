import { NextResponse } from "next/server";
import { refuseUnauthorizedAgent } from "@/lib/agent-auth";
import { applyCallEvent } from "@/lib/runtime";
import type { CallEventPayload } from "@/lib/types";

export async function POST(request: Request) {
  // Machine callback: shared secret only (no browser CSRF/Origin gate).
  const unauthorized = refuseUnauthorizedAgent(request);
  if (unauthorized) return unauthorized;

  let body: Partial<CallEventPayload> = {};
  try {
    body = (await request.json()) as Partial<CallEventPayload>;
  } catch {
    return NextResponse.json({ error: "Invalid JSON" }, { status: 400 });
  }

  if (!body.callId || !body.candidateId || !body.status) {
    return NextResponse.json(
      { error: "callId, candidateId and status required" },
      { status: 400 },
    );
  }

  try {
    const session = applyCallEvent(body as CallEventPayload);
    return NextResponse.json(session);
  } catch {
    return NextResponse.json({ error: "Call event failed" }, { status: 500 });
  }
}
