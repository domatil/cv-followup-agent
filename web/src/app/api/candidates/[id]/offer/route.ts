import { getCandidate, getOffer, updateOffer } from "@/lib/runtime";
import { refuseCrossSiteWrite } from "@/lib/request-guard";
import { privateJson, refuseUnauthenticated } from "@/lib/session";

export async function GET(
  request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const unauthorized = await refuseUnauthenticated(request);
  if (unauthorized) return unauthorized;

  const { id } = await context.params;
  const candidate = getCandidate(id);
  if (!candidate) {
    return privateJson({ error: "Candidate not found" }, { status: 404 });
  }
  return privateJson(getOffer(candidate.id));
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
  let body: { action?: "send" | "accept" | "decline" | "hire" } = {};
  try {
    body = (await request.json()) as typeof body;
  } catch {
    return privateJson({ error: "Invalid JSON" }, { status: 400 });
  }
  if (
    body.action !== "send" &&
    body.action !== "accept" &&
    body.action !== "decline" &&
    body.action !== "hire"
  ) {
    return privateJson({ error: "Invalid action" }, { status: 400 });
  }
  try {
    return privateJson(updateOffer(id, body.action));
  } catch {
    return privateJson({ error: "Candidate not found" }, { status: 404 });
  }
}
