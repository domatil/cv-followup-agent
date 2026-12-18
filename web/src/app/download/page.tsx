export default function DownloadPage() {
  return (
    <main className="flex min-h-full flex-1 flex-col items-center justify-center bg-[var(--bg,#fff)] px-6 py-16 text-[var(--ink,#0a0a0a)]">
      <div className="w-full max-w-md text-center">
        <p className="mb-3 text-[11px] font-medium tracking-[0.14em] text-[var(--blue,#1F3FEF)] uppercase">
          Follow-Up Terminal
        </p>
        <h1 className="mb-3 text-3xl font-medium tracking-tight">
          Quellcode laden
        </h1>
        <p className="mb-8 text-sm leading-relaxed text-[var(--muted,#666)]">
          ZIP mit dem kompletten Projekt (ohne{" "}
          <code className="text-[var(--ink,#0a0a0a)]">node_modules</code>).
          An den Kollegen schicken, entpacken, dann{" "}
          <code className="text-[var(--ink,#0a0a0a)]">npm install</code> und{" "}
          <code className="text-[var(--ink,#0a0a0a)]">npm run dev</code>.
        </p>
        <a
          href="/api/download-source"
          className="inline-flex items-center justify-center gap-2 bg-[var(--blue,#1F3FEF)] px-6 py-3.5 text-sm font-medium text-white no-underline transition hover:brightness-105"
          download="follow-up-terminal.zip"
        >
          ZIP herunterladen
          <span aria-hidden="true">↓</span>
        </a>
        <p className="mt-6 text-xs text-[var(--muted,#666)]">
          Datei: follow-up-terminal.zip · ca. 200&nbsp;KB
        </p>
      </div>
    </main>
  );
}
