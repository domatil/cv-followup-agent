import { Suspense } from "react";
import { IntakeView } from "@/components/intake-view";

export default function IntakePage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl px-4 py-8 text-sm text-[var(--terminal-muted)]">
          Eingang wird geladen …
        </div>
      }
    >
      <IntakeView />
    </Suspense>
  );
}
