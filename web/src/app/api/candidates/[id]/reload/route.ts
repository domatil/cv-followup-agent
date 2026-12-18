import { reloadNewCandidate } from "@/lib/runtime";
import { refuseCrossSiteWrite } from "@/lib/request-guard";
import { privateJson, refuseUnauthenticated } from "@/lib/session";

export async function POST(
  request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const unauthorized = await refuseUnauthenticated(request);
  if (unauthorized) return unauthorized;

  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;

  const { id } = await context.params;
  try {
    return privateJson(reloadNewCandidate(id));
  } catch {
    return privateJson({ error: "Candidate not found" }, { status: 404 });
  }
}
