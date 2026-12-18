import { Suspense } from "react";
import { JobsView } from "@/components/jobs-view";

export default function JobsPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl px-4 py-8 text-sm text-[var(--terminal-muted)]">
          Stellen werden geladen …
        </div>
      }
    >
      <JobsView />
    </Suspense>
  );
}
