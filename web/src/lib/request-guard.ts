import { NextResponse } from "next/server";

/**
 * Refuse cross-site state-changing requests.
 * Allow Sec-Fetch-Site same-origin or none; refuse other values.
 * When Sec-Fetch-Site is absent, refuse if Origin is missing or "null"
 * (do not compare Origin to Host - proxies rewrite Host).
 */
export function refuseCrossSiteWrite(request: Request): NextResponse | null {
  const site = request.headers.get("sec-fetch-site");
  if (site) {
    if (site !== "same-origin" && site !== "none") {
      return NextResponse.json({ error: "Cross-site write refused" }, { status: 403 });
    }
    return null;
  }
  const origin = request.headers.get("origin");
  if (!origin || origin === "null") {
    return NextResponse.json({ error: "Cross-site write refused" }, { status: 403 });
  }
  return null;
}
