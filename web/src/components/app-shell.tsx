"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import {
  Briefcase,
  ClipboardList,
  Inbox,
  LayoutDashboard,
  Search,
  Settings,
  Users,
} from "lucide-react";
import { AppFooter } from "@/components/app-footer";
import { RouteTransition } from "@/components/motion/route-transition";
import { useDetailPanel } from "@/components/swiss/detail-panel-context";
import { fetchJobs } from "@/lib/backend";
import type { JobPosting } from "@/lib/types";
import { cn } from "@/lib/utils";

const RAIL = [
  { href: "/", label: "Start", icon: LayoutDashboard },
  { href: "/pipeline", label: "Bewerbungen", icon: ClipboardList },
  { href: "/jobs", label: "Stellen", icon: Briefcase },
  { href: "/intake", label: "Eingang", icon: Inbox },
  { href: "/pool", label: "Pool", icon: Users },
] as const;

function isActive(pathname: string, href: string) {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

const PERIODS = [
  { value: "", label: "Eingang: alle" },
  { value: "0", label: "Eingang: heute" },
  { value: "7", label: "Eingang: 7 Tage" },
  { value: "30", label: "Eingang: 30 Tage" },
] as const;

/** Search, job and period filters. They drive the Bewerbungen list through the URL (q, job, since). */
function HeaderTools() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const onList = pathname === "/pipeline";
  const [query, setQuery] = useState(onList ? searchParams.get("q") ?? "" : "");
  const [jobs, setJobs] = useState<JobPosting[]>([]);

  useEffect(() => {
    let alive = true;
    fetchJobs()
      .then((list) => alive && setJobs(list))
      .catch(() => alive && setJobs([]));
    return () => {
      alive = false;
    };
  }, []);

  function go(update: Record<string, string | null>, replace = false) {
    const params = new URLSearchParams(onList ? searchParams.toString() : "");
    for (const [key, value] of Object.entries(update)) {
      if (value) params.set(key, value);
      else params.delete(key);
    }
    const qs = params.toString();
    const url = `/pipeline${qs ? `?${qs}` : ""}`;
    if (replace && onList) router.replace(url);
    else router.push(url);
  }

  return (
    <div className="top-header__tools">
      <form
        role="search"
        className="hairline-box"
        onSubmit={(e) => {
          e.preventDefault();
          go({ q: query.trim() || null });
        }}
      >
        <Search size={12} strokeWidth={1.25} aria-hidden="true" />
        <label htmlFor="header-search" className="sr-only">
          Bewerbungen durchsuchen
        </label>
        <input
          id="header-search"
          type="search"
          placeholder="Name, E-Mail, Stelle"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            if (onList) go({ q: e.target.value.trim() || null }, true);
          }}
          className="w-36 border-0 bg-transparent text-[12px] text-[var(--ink)] outline-none placeholder:text-[var(--ink-3)]"
        />
      </form>
      <label className="hairline-box cursor-pointer">
        <span className="sr-only">Stelle</span>
        <select
          value={onList ? searchParams.get("job") ?? "" : ""}
          onChange={(e) => go({ job: e.target.value || null })}
          className="max-w-44 cursor-pointer truncate border-0 bg-transparent text-[12px] text-[var(--ink-2)] outline-none"
        >
          <option value="">Alle Stellen</option>
          {jobs.map((job) => (
            <option key={job.id} value={job.id}>
              {job.title}
            </option>
          ))}
        </select>
      </label>
      <label className="hairline-box cursor-pointer">
        <span className="sr-only">Zeitraum</span>
        <select
          value={onList ? searchParams.get("since") ?? "" : ""}
          onChange={(e) => go({ since: e.target.value || null })}
          className="cursor-pointer border-0 bg-transparent text-[12px] text-[var(--ink-2)] outline-none"
        >
          {PERIODS.map((p) => (
            <option key={p.value} value={p.value}>
              {p.label}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

function DetailPanelView() {
  const { panel } = useDetailPanel();
  if (!panel) {
    return (
      <aside className="detail-panel" aria-label="Detail">
        <div className="detail-panel__mark" aria-hidden="true" />
        <h2 className="detail-panel__title">Keine Auswahl</h2>
        <p className="text-[11px] text-[var(--blue-ink-2)]">
          Wähle eine Bewerbung oder Kennzahl, um Details hier zu sehen.
        </p>
      </aside>
    );
  }
  return (
    <aside className="detail-panel" aria-label={panel.title}>
      <div className="flex items-start justify-between gap-3">
        <h2 className="detail-panel__title">{panel.title}</h2>
        <span className="detail-panel__mark" aria-hidden="true" />
      </div>
      {panel.kpi ? (
        <div>
          {panel.kpiLabel ? (
            <p className="mb-1 text-[9px] text-[var(--blue-ink-2)]">
              {panel.kpiLabel}
            </p>
          ) : null}
          <p className="type-panel-kpi text-[var(--blue-ink)]">{panel.kpi}</p>
        </div>
      ) : null}
      <div>
        {panel.rows.map((row) => (
          <div key={row.label} className="detail-panel__row">
            <span className="detail-panel__label">{row.label}</span>
            <span className="detail-panel__value">{row.value}</span>
          </div>
        ))}
      </div>
      {panel.href ? (
        <Link
          href={panel.href}
          className="mt-4 inline-flex w-fit items-center gap-1 border border-[var(--blue-ink)] px-3 py-1.5 text-[11px] text-[var(--blue-ink)] transition-colors hover:bg-[var(--blue-ink)] hover:text-[var(--blue)]"
        >
          Öffnen ↗
        </Link>
      ) : null}
    </aside>
  );
}

function ShellInner({
  children,
  eyebrow,
  wide,
}: {
  children: React.ReactNode;
  eyebrow?: string;
  wide?: boolean;
}) {
  const pathname = usePathname();

  return (
    <div className="app-frame">
      <div className="app-chrome">
        <nav className="icon-rail" aria-label="Hauptbereiche">
          <div className="icon-rail__group">
            {RAIL.map((item) => {
              const Icon = item.icon;
              const active = isActive(pathname, item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  title={item.label}
                  aria-label={item.label}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "icon-rail__link",
                    active && "icon-rail__link--active",
                  )}
                >
                  <Icon size={16} strokeWidth={1.25} absoluteStrokeWidth />
                  <span className="icon-rail__label">{item.label}</span>
                </Link>
              );
            })}
          </div>
          <Link
            href="/settings"
            title="System"
            aria-label="System"
            aria-current={isActive(pathname, "/settings") ? "page" : undefined}
            className={cn(
              "icon-rail__link",
              isActive(pathname, "/settings") && "icon-rail__link--active",
            )}
          >
            <Settings size={16} strokeWidth={1.25} absoluteStrokeWidth />
            <span className="icon-rail__label">System</span>
          </Link>
        </nav>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="top-header">
            <Link href="/" className="top-header__logo">
              Terminal°
            </Link>
            <Suspense
              fallback={<div className="top-header__tools" aria-hidden="true" />}
            >
              <HeaderTools />
            </Suspense>
          </header>

          <div className="workspace">
            <div className="workspace__main">
              <div className={cn("workspace__body", wide && "max-w-none")}>
                {eyebrow ? (
                  <p className="type-micro mb-2">{eyebrow}</p>
                ) : null}
                <RouteTransition>{children}</RouteTransition>
              </div>
              <AppFooter />
            </div>
            <DetailPanelView />
          </div>
        </div>
      </div>

      <nav className="mobile-nav" aria-label="Mobil">
        {RAIL.map((item) => {
          const Icon = item.icon;
          const active = isActive(pathname, item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-label={item.label}
              aria-current={active ? "page" : undefined}
            >
              <Icon size={16} strokeWidth={1.25} absoluteStrokeWidth />
            </Link>
          );
        })}
        <Link
          href="/settings"
          aria-label="Einstellungen"
          aria-current={isActive(pathname, "/settings") ? "page" : undefined}
        >
          <Settings size={16} strokeWidth={1.25} absoluteStrokeWidth />
        </Link>
      </nav>
    </div>
  );
}

export function AppShell({
  children,
  eyebrow,
  wide,
}: {
  children: React.ReactNode;
  eyebrow?: string;
  wide?: boolean;
}) {
  return (
    <ShellInner eyebrow={eyebrow} wide={wide}>
      {children}
    </ShellInner>
  );
}
