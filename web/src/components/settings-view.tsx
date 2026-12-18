"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/app-shell";
import {
  apiBaseUrl,
  backendConfigured,
  probeBackendHealth,
} from "@/lib/backend";
import {
  COMM_TEMPLATES,
  INVITE_REASON_CODES,
  POOL_REASON_CODES,
  REJECT_REASON_CODES,
} from "@/lib/types";

export function SettingsView() {
  const [health, setHealth] = useState<{
    ok: boolean;
    mode: string;
    detail?: string;
    voiceProvider?: string;
    livekitConfigured?: boolean;
    langfuseConfigured?: boolean;
  } | null>(null);
  const [contractVersion, setContractVersion] = useState<string | null>(null);

  useEffect(() => {
    void probeBackendHealth().then(setHealth);
    fetch("/api/contract")
      .then((r) => r.json())
      .then((body: { version?: string }) => setContractVersion(body.version ?? null))
      .catch(() => setContractVersion(null));
  }, []);

  return (
    <AppShell>
      <div className="space-y-8">
        <div className="space-y-2">
          <h1 className="text-[length:var(--type-2xl)] font-semibold tracking-tight">
            Einstellungen
          </h1>
          <p className="max-w-2xl text-sm text-[var(--terminal-muted)]">
            Grundcodes, Vorlagen und Agent-Nahtstelle. Details:{" "}
            <code className="text-xs">INTEGRATION.md</code>
          </p>
        </div>

        <section className="space-y-3 border border-[var(--terminal-line)] bg-[var(--terminal-surface)] p-4">
          <h2 className="text-lg font-semibold">Anruf-Agent (Integration)</h2>
          <dl className="grid gap-2 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs text-[var(--terminal-muted)]">Modus</dt>
              <dd>
                {backendConfigured() ? "Backend (NEXT_PUBLIC_API_BASE)" : "Sample (/api)"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-[var(--terminal-muted)]">API-Basis</dt>
              <dd className="break-all text-xs tracking-tight">
                {apiBaseUrl() ?? "(leer → lokal)"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-[var(--terminal-muted)]">Health</dt>
              <dd>
                {!health
                  ? "prüft…"
                  : health.ok
                    ? `ok · ${health.mode}`
                    : `fehler · ${health.detail ?? health.mode}`}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-[var(--terminal-muted)]">Seam-Version</dt>
              <dd>{contractVersion ?? "-"}</dd>
            </div>
            <div>
              <dt className="text-xs text-[var(--terminal-muted)]">Voice Provider</dt>
              <dd>{health?.voiceProvider ?? "-"}</dd>
            </div>
            <div>
              <dt className="text-xs text-[var(--terminal-muted)]">LiveKit konfiguriert</dt>
              <dd>{health?.livekitConfigured == null ? "-" : health.livekitConfigured ? "ja" : "nein"}</dd>
            </div>
            <div>
              <dt className="text-xs text-[var(--terminal-muted)]">Langfuse konfiguriert</dt>
              <dd>{health?.langfuseConfigured == null ? "-" : health.langfuseConfigured ? "ja" : "nein"}</dd>
            </div>
          </dl>
          <ol className="list-decimal space-y-1 pl-5 text-sm text-[var(--terminal-muted)]">
            <li>
              FastAPI liefert Pflicht-Endpoints aus{" "}
              <code className="text-xs">/api/contract</code>
            </li>
            <li>
              <code className="text-xs">NEXT_PUBLIC_API_BASE=/terminal</code>. Next reicht
              die Anfragen an FastAPI weiter. Der Browser bleibt auf diesem Origin.
            </li>
            <li>
              Agent-Callbacks:{" "}
              <code className="text-xs">POST /api/agent/call-events</code> und{" "}
              <code className="text-xs">POST /api/agent/profile</code> mit{" "}
              <code className="text-xs">AGENT_WEBHOOK_SECRET</code> + Header{" "}
              <code className="text-xs">X-Agent-Secret</code>
            </li>
            <li>
              Beispiele unter{" "}
              <code className="text-xs">fixtures/agent/*.example.json</code>
            </li>
          </ol>
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Grundcodes Einladung</h2>
          <ul className="border border-[var(--terminal-line)] bg-[var(--terminal-surface)] text-sm">
            {INVITE_REASON_CODES.map((r) => (
              <li
                key={r.code}
                className="flex justify-between gap-4 border-b border-[var(--terminal-line)] px-3 py-2 last:border-0"
              >
                <span>{r.label}</span>
                <code className="text-xs text-[var(--terminal-muted)]">{r.code}</code>
              </li>
            ))}
          </ul>
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Grundcodes Absage</h2>
          <ul className="border border-[var(--terminal-line)] bg-[var(--terminal-surface)] text-sm">
            {REJECT_REASON_CODES.map((r) => (
              <li
                key={r.code}
                className="flex justify-between gap-4 border-b border-[var(--terminal-line)] px-3 py-2 last:border-0"
              >
                <span>{r.label}</span>
                <code className="text-xs text-[var(--terminal-muted)]">{r.code}</code>
              </li>
            ))}
          </ul>
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Grundcodes Talentpool</h2>
          <ul className="border border-[var(--terminal-line)] bg-[var(--terminal-surface)] text-sm">
            {POOL_REASON_CODES.map((r) => (
              <li
                key={r.code}
                className="flex justify-between gap-4 border-b border-[var(--terminal-line)] px-3 py-2 last:border-0"
              >
                <span>{r.label}</span>
                <code className="text-xs text-[var(--terminal-muted)]">{r.code}</code>
              </li>
            ))}
          </ul>
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Kommunikationsvorlagen</h2>
          <ul className="space-y-3">
            {COMM_TEMPLATES.map((t) => (
              <li
                key={t.id}
                className="border border-[var(--terminal-line)] bg-[var(--terminal-surface)] p-4 text-sm"
              >
                <p className="font-medium">{t.label}</p>
                <p className="mt-1 text-xs text-[var(--terminal-muted)]">
                  {t.id} · Betreff: {t.subject}
                </p>
                <pre className="mt-2 whitespace-pre-wrap font-sans text-[var(--terminal-muted)]">
                  {t.body}
                </pre>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </AppShell>
  );
}
