import { listMessages, sendCommunication } from "@/lib/runtime";
import { refuseCrossSiteWrite } from "@/lib/request-guard";
import { privateJson, refuseUnauthenticated } from "@/lib/session";

export async function GET(
  request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const unauthorized = await refuseUnauthenticated(request);
  if (unauthorized) return unauthorized;

  const { id } = await context.params;
  return privateJson(listMessages(id));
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
  let body: { templateId?: string } = {};
  try {
    body = (await request.json()) as typeof body;
  } catch {
    return privateJson({ error: "Invalid JSON" }, { status: 400 });
  }
  if (!body.templateId) {
    return privateJson({ error: "templateId required" }, { status: 400 });
  }
  try {
    return privateJson(sendCommunication(id, body.templateId));
  } catch {
    return privateJson({ error: "Candidate not found" }, { status: 404 });
  }
}
