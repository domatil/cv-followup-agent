import { Suspense } from "react";
import { JobDetailView } from "@/components/job-detail-view";
import { JOBS } from "@/lib/seed";

export function generateStaticParams() {
  return JOBS.map((j) => ({ id: j.id }));
}

async function JobBody({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <JobDetailView id={id} />;
}

export default function JobPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl px-4 py-8 text-sm text-[var(--terminal-muted)]">
          Stelle wird geladen …
        </div>
      }
    >
      <JobBody params={params} />
    </Suspense>
  );
}
