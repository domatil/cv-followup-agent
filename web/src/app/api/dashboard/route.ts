import { dashboardStats } from "@/lib/runtime";
import { privateJson, refuseUnauthenticated } from "@/lib/session";

export async function GET(request: Request) {
  const unauthorized = await refuseUnauthenticated(request);
  if (unauthorized) return unauthorized;

  return privateJson(dashboardStats());
}
