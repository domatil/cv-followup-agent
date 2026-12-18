import { getCall } from "@/lib/runtime";
import { privateJson, refuseUnauthenticated } from "@/lib/session";

export async function GET(
  request: Request,
  context: { params: Promise<{ callId: string }> },
) {
  const unauthorized = await refuseUnauthenticated(request);
  if (unauthorized) return unauthorized;

  const { callId } = await context.params;
  const call = getCall(callId);
  if (!call) {
    return privateJson({ error: "Call not found" }, { status: 404 });
  }
  return privateJson(call);
}
