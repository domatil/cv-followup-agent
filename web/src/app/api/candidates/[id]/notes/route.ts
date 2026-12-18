import { addNote, getCandidate, listNotes } from "@/lib/runtime";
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
  return privateJson(listNotes(candidate.id));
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
  const candidate = getCandidate(id);
  if (!candidate) {
    return privateJson({ error: "Candidate not found" }, { status: 404 });
  }

  let body: { body?: string } = {};
  try {
    body = (await request.json()) as { body?: string };
  } catch {
    return privateJson({ error: "Invalid JSON" }, { status: 400 });
  }
  if (!body.body?.trim()) {
    return privateJson({ error: "body required" }, { status: 400 });
  }

  return privateJson(addNote(candidate.id, body.body.trim()));
}
