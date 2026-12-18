import { NextResponse } from "next/server";
import { AGENT_SEAM_VERSION } from "@/lib/contract-catalog";

export async function GET() {
  const apiBase = process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") || null;
  return NextResponse.json({
    ok: true,
    app: "follow-up-terminal",
    mode: apiBase ? "backend" : "sample",
    seamVersion: AGENT_SEAM_VERSION,
    apiBase,
    agentCallbacksEnabled: Boolean(process.env.AGENT_WEBHOOK_SECRET?.trim()),
    contractPath: "/api/contract",
    docs: "INTEGRATION.md",
  });
}
