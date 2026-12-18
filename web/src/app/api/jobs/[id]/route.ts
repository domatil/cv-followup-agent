import { getJob, listCandidates } from "@/lib/runtime";
import { privateJson, refuseUnauthenticated } from "@/lib/session";

export async function GET(
  request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const unauthorized = await refuseUnauthenticated(request);
  if (unauthorized) return unauthorized;

  const { id } = await context.params;
  try {
    const job = getJob(id);
    const pipeline = listCandidates().filter((c) => c.jobId === id);
    return privateJson({ ...job, pipelineCount: pipeline.length, pipeline });
  } catch {
    return privateJson({ error: "Job not found" }, { status: 404 });
  }
}
