import { Suspense } from "react";
import { DashboardView } from "@/components/dashboard-view";

export default function HomePage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl px-4 py-8 text-sm text-[var(--terminal-muted)]">
          Dashboard wird geladen …
        </div>
      }
    >
      <DashboardView />
    </Suspense>
  );
}
