import { recordDecision } from "@/lib/runtime";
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
  let body: {
    decision?: "invite" | "reject" | "pool" | string;
    note?: string;
    reasonCodes?: string[];
    overrideOpenPoints?: boolean;
    overrideReason?: string;
  } = {};
  try {
    body = (await request.json()) as typeof body;
  } catch {
    return privateJson({ error: "Invalid JSON" }, { status: 400 });
  }

  if (
    body.decision !== "invite" &&
    body.decision !== "reject" &&
    body.decision !== "pool"
  ) {
    return privateJson(
      { error: "decision must be invite, reject or pool" },
      { status: 400 },
    );
  }

  try {
    const candidate = recordDecision(id, {
      decision: body.decision,
      note: body.note,
      reasonCodes: body.reasonCodes ?? [],
      overrideOpenPoints: body.overrideOpenPoints,
      overrideReason: body.overrideReason,
    });
    return privateJson(candidate);
  } catch (err) {
    const code = err instanceof Error ? err.message : "error";
    if (code === "not_found") {
      return privateJson({ error: "Candidate not found" }, { status: 404 });
    }
    if (code === "in_call") {
      return privateJson(
        { error: "Während des Anrufs keine Entscheidung." },
        { status: 409 },
      );
    }
    if (code === "not_ready") {
      return privateJson(
        { error: "Profil noch nicht bereit." },
        { status: 409 },
      );
    }
    if (code === "open_points_block") {
      return privateJson(
        {
          error:
            "Offene Muss-Punkte. Override mit Begründung nötig, oder zuerst bestätigen.",
        },
        { status: 409 },
      );
    }
    if (code === "reason_required") {
      return privateJson(
        { error: "Absage oder Pool braucht mindestens einen Grundcode." },
        { status: 400 },
      );
    }
    return privateJson({ error: "Decide failed" }, { status: 500 });
  }
}
