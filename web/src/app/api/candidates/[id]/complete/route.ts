import { completeIncomplete } from "@/lib/runtime";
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
    return privateJson(completeIncomplete(id));
  } catch {
    return privateJson({ error: "Candidate not found" }, { status: 404 });
  }
}
