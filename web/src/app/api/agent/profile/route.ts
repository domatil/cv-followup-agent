import { NextResponse } from "next/server";
import { refuseUnauthorizedAgent } from "@/lib/agent-auth";
import { publishAgentProfile } from "@/lib/runtime";
import type { ProfilePublishPayload } from "@/lib/types";

export async function POST(request: Request) {
  // Machine callback: shared secret only (no browser CSRF/Origin gate).
  const unauthorized = refuseUnauthorizedAgent(request);
  if (unauthorized) return unauthorized;

  let body: Partial<ProfilePublishPayload> = {};
  try {
    body = (await request.json()) as Partial<ProfilePublishPayload>;
  } catch {
    return NextResponse.json({ error: "Invalid JSON" }, { status: 400 });
  }

  if (!body.candidateId || !body.profile) {
    return NextResponse.json(
      { error: "candidateId and profile required" },
      { status: 400 },
    );
  }

  try {
    const candidate = publishAgentProfile(body as ProfilePublishPayload);
    return NextResponse.json(candidate);
  } catch (err) {
    const code = err instanceof Error ? err.message : "error";
    if (code === "not_found") {
      return NextResponse.json({ error: "Candidate not found" }, { status: 404 });
    }
    return NextResponse.json({ error: "Profile publish failed" }, { status: 500 });
  }
}
