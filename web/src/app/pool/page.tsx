import { Suspense } from "react";
import { PoolView } from "@/components/pool-view";

export default function PoolPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl px-4 py-8 text-sm text-[var(--terminal-muted)]">
          Pool wird geladen …
        </div>
      }
    >
      <PoolView />
    </Suspense>
  );
}
