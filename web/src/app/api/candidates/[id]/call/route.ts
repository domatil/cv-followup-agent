import { createCall } from "@/lib/runtime";
import { refuseCrossSiteWrite } from "@/lib/request-guard";
import type { CreateCallRequest } from "@/lib/types";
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
  let opts: CreateCallRequest = {};
  try {
    opts = (await request.json()) as CreateCallRequest;
  } catch {
    opts = {};
  }
  try {
    const session = createCall(id, opts);
    return privateJson(session);
  } catch (err) {
    const code = err instanceof Error ? err.message : "error";
    if (code === "not_found") {
      return privateJson({ error: "Candidate not found" }, { status: 404 });
    }
    if (code === "not_planned") {
      return privateJson(
        { error: "Noch nicht geplant. Zuerst Vorverarbeitung (Reload)." },
        { status: 409 },
      );
    }
    if (code === "already_in_call") {
      return privateJson(
        { error: "Es läuft bereits ein Anruf." },
        { status: 409 },
      );
    }
    return privateJson({ error: "Call create failed" }, { status: 500 });
  }
}
