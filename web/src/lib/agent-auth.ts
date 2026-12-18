import { NextResponse } from "next/server";

/**
 * Agent → terminal callbacks require AGENT_WEBHOOK_SECRET.
 * Missing secret or mismatch → 401 (no open fallback).
 */
export function refuseUnauthorizedAgent(request: Request): NextResponse | null {
  const expected = process.env.AGENT_WEBHOOK_SECRET?.trim();
  if (!expected) {
    return NextResponse.json(
      {
        error: "Agent callbacks disabled",
        hint: "Set AGENT_WEBHOOK_SECRET and send X-Agent-Secret",
      },
      { status: 401 },
    );
  }
  const got =
    request.headers.get("x-agent-secret") ??
    request.headers.get("authorization")?.replace(/^Bearer\s+/i, "");
  if (!got || got !== expected) {
    return NextResponse.json({ error: "Unauthorized agent callback" }, { status: 401 });
  }
  return null;
}
