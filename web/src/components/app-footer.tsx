import Link from "next/link";

export function AppFooter() {
  return (
    <footer className="app-footer">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <p>Follow-Up Terminal · Fakten, keine Scores</p>
        <div className="flex flex-wrap gap-4">
          <Link
            href="/pipeline?filter=ready"
            className="text-[var(--ink)] underline-offset-2 hover:underline"
          >
            Nächste Entscheidung
          </Link>
          <Link
            href="/settings"
            className="text-[var(--ink-2)] underline-offset-2 hover:underline"
          >
            Agent-Nahtstelle
          </Link>
        </div>
      </div>
    </footer>
  );
}