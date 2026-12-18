import { getCandidate, listEvents } from "@/lib/runtime";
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
  return privateJson(listEvents(candidate.id));
}
