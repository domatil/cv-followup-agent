import { Suspense } from "react";
import { PipelineView } from "@/components/pipeline-view";

export default function PipelinePage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl px-4 py-8 text-sm text-[var(--terminal-muted)]">
          Bewerbungen werden geladen …
        </div>
      }
    >
      <PipelineView />
    </Suspense>
  );
}
