import { intakeApplication } from "@/lib/runtime";
import { refuseCrossSiteWrite } from "@/lib/request-guard";
import type { IntakePayload } from "@/lib/types";
import { privateJson, refuseUnauthenticated } from "@/lib/session";

export async function POST(request: Request) {
  const unauthorized = await refuseUnauthenticated(request);
  if (unauthorized) return unauthorized;

  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;

  let body: Partial<IntakePayload> = {};
  try {
    body = (await request.json()) as Partial<IntakePayload>;
  } catch {
    return privateJson({ error: "Invalid JSON" }, { status: 400 });
  }

  if (!body.fullName?.trim() || !body.email?.trim() || !body.jobId) {
    return privateJson(
      { error: "Name, E-Mail und Stelle sind Pflicht." },
      { status: 400 },
    );
  }

  try {
    const candidate = intakeApplication({
      fullName: body.fullName,
      email: body.email,
      phone: body.phone,
      jobId: body.jobId,
      source: body.source || "Direct apply",
      cvFileName: body.cvFileName,
      incomplete: body.incomplete,
    });
    return privateJson(candidate, { status: 201 });
  } catch (err) {
    const code = err instanceof Error ? err.message : "error";
    if (code === "job_not_found") {
      return privateJson({ error: "Stelle nicht gefunden" }, { status: 404 });
    }
    if (code === "invalid_intake") {
      return privateJson({ error: "Ungültige Eingabe" }, { status: 400 });
    }
    return privateJson({ error: "Intake failed" }, { status: 500 });
  }
}
