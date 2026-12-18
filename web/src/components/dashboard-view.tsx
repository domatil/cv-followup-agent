"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { ArrowLink } from "@/components/motion/arrow-link";
import { CandidateStatusPill } from "@/components/status-pill";
import { CountUp } from "@/components/swiss/count-up";
import { useDetailPanel } from "@/components/swiss/detail-panel-context";
import { DotMatrix } from "@/components/swiss/dot-matrix";
import { TrendChart } from "@/components/swiss/trend-chart";
import { fetchCandidates, fetchDashboard } from "@/lib/backend";
import { formatAtDate, statusLabel } from "@/lib/labels";
import type { Candidate } from "@/lib/types";

type Stats = Awaited<ReturnType<typeof fetchDashboard>>;

const TIME_TABS = ["Jahr", "Quartal", "Woche", "Monat"] as const;

function Spark({ active }: { active?: boolean }) {
  return (
    <svg
      width="72"
      height="28"
      viewBox="0 0 72 28"
      className="swiss-card__spark"
      aria-hidden="true"
    >
      <path
        d="M1 22 L12 18 L22 20 L34 10 L44 14 L56 6 L71 12"
        fill="none"
        stroke={active ? "white" : "var(--ink)"}
        strokeWidth="1"
      />
    </svg>
  );
}

export function DashboardView() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [queue, setQueue] = useState<Candidate[]>([]);
  const [all, setAll] = useState<Candidate[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [timeTab, setTimeTab] = useState(0);
  const [activeCard, setActiveCard] = useState(0);
  const { setPanel } = useDetailPanel();

  useEffect(() => {
    let cancelled = false;
    Promise.all([fetchDashboard(), fetchCandidates()])
      .then(([dash, list]) => {
        if (cancelled) return;
        setStats(dash);
        setAll(list);
        const focus = list.filter((c) =>
          ["NEW", "INCOMPLETE", "PLANNED", "CALL_READY", "PROFILE_READY"].includes(
            c.status,
          ),
        );
        setQueue(focus.slice(0, 6));
        const first = focus[0] ?? list[0];
        if (first) {
          setPanel({
            title: first.fullName,
            kpiLabel: "Status",
            kpi: statusLabel(first.status),
            rows: [
              { label: "Stelle", value: first.roleTitle },
              { label: "Quelle", value: first.source },
              { label: "Aktualisiert", value: formatAtDate(first.updatedAt) },
              { label: "E-Mail", value: first.email },
            ],
            href: `/candidates/${first.id}`,
          });
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Laden fehlgeschlagen");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [setPanel]);

  const readyPct = useMemo(() => {
    if (!stats || stats.total === 0) return 0;
    return (stats.readyToDecide / stats.total) * 100;
  }, [stats]);

  const matrixValues = useMemo(() => {
    if (!stats) return [1, 1, 1, 1];
    return [
      stats.intake,
      stats.clarification,
      stats.interview,
      stats.offer + stats.readyToDecide,
    ];
  }, [stats]);

  const trendPoints = useMemo(() => {
    // Real activity: count candidates by calendar day of updatedAt
    const buckets = new Map<string, number>();
    for (const c of all) {
      const d = new Date(c.updatedAt);
      if (Number.isNaN(d.getTime())) continue;
      const key = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
      buckets.set(key, (buckets.get(key) ?? 0) + 1);
    }
    const sorted = [...buckets.entries()].sort((a, b) =>
      a[0] < b[0] ? -1 : 1,
    );
    if (sorted.length === 0) {
      return [{ label: "–", value: 0, date: undefined as string | undefined }];
    }
    return sorted.map(([key, value]) => {
      const parts = key.split("-").map(Number);
      const m = parts[1] ?? 0;
      const day = parts[2] ?? 0;
      const months = [
        "Jan",
        "Feb",
        "Mär",
        "Apr",
        "Mai",
        "Jun",
        "Jul",
        "Aug",
        "Sep",
        "Okt",
        "Nov",
        "Dez",
      ];
      return {
        label: `${day}.${months[m] ?? ""}`,
        value,
        date: key as string | undefined,
      };
    });
  }, [all]);

  const bands = useMemo(() => {
    if (trendPoints.length < 2) return [];
    // Highlight days with PROFILE_READY updates as event bands (real statuses)
    const readyDays = new Set(
      all
        .filter((c) => c.status === "PROFILE_READY" || c.status === "IN_CALL")
        .map((c) => {
          const d = new Date(c.updatedAt);
          return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
        }),
    );
    const bandsOut: Array<{ fromIndex: number; toIndex: number }> = [];
    trendPoints.forEach((p, i) => {
      if (p.date && readyDays.has(p.date)) {
        bandsOut.push({ fromIndex: Math.max(0, i - 0), toIndex: i });
      }
    });
    return bandsOut.slice(0, 3);
  }, [all, trendPoints]);

  const cards = useMemo(() => {
    if (!stats) return [];
    return [
      {
        title: "Bereit zur Entscheidung",
        sub: `${stats.readyToDecide} Fälle`,
        href: "/pipeline?filter=ready",
      },
      {
        title: "Eingang / Triage",
        sub: `${stats.intake} offen`,
        href: "/pipeline?filter=new",
      },
      {
        title: "Klärung Follow-up",
        sub: `${stats.clarification} aktiv`,
        href: "/pipeline?filter=needs_call",
      },
      {
        title: "Offene Stellen",
        sub: `${stats.openJobs} ausgeschrieben`,
        href: "/jobs",
      },
    ];
  }, [stats]);

  const delta =
    stats && stats.total > 0
      ? `• ${stats.readyToDecide} von ${stats.total} bereit`
      : null;

  return (
    <AppShell eyebrow={stats ? `${stats.total} Bewerbungen` : undefined}>
      <div className="space-y-8">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0 flex-1">
            <Link
              href="/pipeline"
              className="type-micro mb-3 inline-flex text-[var(--ink-2)] no-underline hover:text-[var(--ink)]"
            >
              ← Zu den Bewerbungen
            </Link>
            <h1 className="type-page">Entscheidungsrisiko</h1>
            <p className="type-micro mt-1">
              Anteil der Fälle mit fertigem Profil, Vorentscheid offen
            </p>

            <div className="mt-6 flex flex-wrap items-start gap-2">
              <p className="type-hero tabular text-[var(--ink)]">
                <CountUp value={readyPct} decimals={1} suffix="%" />
              </p>
              {delta ? <span className="delta-sup">{delta}</span> : null}
            </div>
          </div>

          <div className="flex flex-col items-stretch gap-3 sm:items-end">
            <div className="time-tabs" role="tablist" aria-label="Zeitraum">
              {TIME_TABS.map((tab, i) => (
                <button
                  key={tab}
                  type="button"
                  role="tab"
                  aria-selected={i === timeTab}
                  onClick={() => setTimeTab(i)}
                >
                  {tab}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              <ArrowLink href="/intake">Bewerbung erfassen</ArrowLink>
              <ArrowLink href="/pipeline?filter=ready" variant="secondary">
                Nächste Entscheidung
              </ArrowLink>
            </div>
          </div>
        </div>

        {error ? (
          <p
            role="alert"
            className="border border-[var(--line)] bg-[var(--canvas)] px-3 py-2 text-[12px] text-[var(--ink)]"
          >
            {error}
          </p>
        ) : null}

        <section>
          <h2 className="type-section mb-3">Bewerbungen nach Phase</h2>
          <DotMatrix
            values={matrixValues}
            markers={[
              { label: "Eingang", position: 0.12 },
              { label: "Klärung", position: 0.38 },
              { label: "Entscheidung", position: 0.78 },
            ]}
            height={64}
          />
        </section>

        <TrendChart
          title="Aktivität nach Aktualisierung"
          points={trendPoints}
          bands={bands}
          seriesTabs={["Alle Ø", "Bereit", "Eingang"]}
          activeSeries={0}
          annotation={
            bands.length > 0
              ? `↑ ${stats?.readyToDecide ?? 0} bereit zur Entscheidung`
              : undefined
          }
        />

        <section className="space-y-3">
          <div className="flex items-end justify-between gap-3">
            <h2 className="type-section">Meine Queue</h2>
            <Link
              href="/pipeline"
              className="type-micro text-[var(--ink-2)] underline-offset-2 hover:underline"
            >
              Zu den Bewerbungen
            </Link>
          </div>
          {queue.length === 0 && stats ? (
            <p className="border border-[var(--line)] px-4 py-8 text-[12px] text-[var(--ink-2)]">
              Keine offenen Triage- oder Follow-up-Fälle.
            </p>
          ) : (
            <ul className="border border-[var(--line)]">
              {queue.map((c) => (
                <li key={c.id} className="border-b border-[var(--line)] last:border-b-0">
                  <button
                    type="button"
                    className="list-shift flex w-full cursor-pointer flex-col gap-2 px-4 py-3.5 text-left sm:flex-row sm:items-center sm:justify-between"
                    onClick={() =>
                      setPanel({
                        title: c.fullName,
                        kpiLabel: "Status",
                        kpi: statusLabel(c.status),
                        rows: [
                          { label: "Stelle", value: c.roleTitle },
                          { label: "Quelle", value: c.source },
                          {
                            label: "Aktualisiert",
                            value: formatAtDate(c.updatedAt),
                          },
                          { label: "E-Mail", value: c.email },
                        ],
                        href: `/candidates/${c.id}`,
                      })
                    }
                  >
                    <div className="min-w-0">
                      <p className="text-[12px] font-medium">{c.fullName}</p>
                      <p className="type-micro truncate">
                        {c.roleTitle} · {formatAtDate(c.updatedAt)}
                      </p>
                    </div>
                    <div className="flex items-center gap-3">
                      <CandidateStatusPill status={c.status} />
                      <span className="list-shift__action" aria-hidden="true">
                        Öffnen →
                      </span>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <div className="swiss-cards" role="list">
          {cards.map((card, i) => {
            const active = i === activeCard;
            return (
              <Link
                key={card.href}
                href={card.href}
                role="listitem"
                className={`swiss-card ${active ? "swiss-card--active" : ""}`}
                onMouseEnter={() => setActiveCard(i)}
                onFocus={() => setActiveCard(i)}
              >
                <span className="swiss-card__dot" aria-hidden="true" />
                <span className="swiss-card__arrow" aria-hidden="true">
                  ↗
                </span>
                <p className="swiss-card__title">
                  {card.title}
                  <br />
                  {card.sub}
                </p>
                <Spark active={active} />
              </Link>
            );
          })}
        </div>
      </div>
    </AppShell>
  );
}
