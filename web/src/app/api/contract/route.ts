import { NextResponse } from "next/server";
import { CONTRACT_CATALOG } from "@/lib/contract-catalog";
import { backendConfigured } from "@/lib/backend";

export async function GET() {
  return NextResponse.json({
    ...CONTRACT_CATALOG,
    runtime: {
      mode: backendConfigured() ? "backend" : "sample",
      apiBase: process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") || null,
      agentCallbacksEnabled: Boolean(process.env.AGENT_WEBHOOK_SECRET?.trim()),
    },
  });
}
