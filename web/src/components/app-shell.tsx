"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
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
import { cn } from "@/lib/utils";

const RAIL = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/pipeline", label: "Pipeline", icon: ClipboardList },
  { href: "/jobs", label: "Stellen", icon: Briefcase },
  { href: "/intake", label: "Eingang", icon: Inbox },
  { href: "/pool", label: "Talentpool", icon: Users },
] as const;

const TABS = [
  { href: "/", label: "Start" },
  { href: "/pipeline", label: "Pipeline" },
  { href: "/jobs", label: "Stellen" },
  { href: "/intake", label: "Eingang" },
  { href: "/pool", label: "Pool" },
  { href: "/settings", label: "System" },
] as const;

function isActive(pathname: string, href: string) {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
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
  const [dateLabel, setDateLabel] = useState("––/––/–– – …");
  useEffect(() => {
    const today = new Date();
    const label = `${String(today.getDate()).padStart(2, "0")}/${String(
      today.getMonth() + 1,
    ).padStart(2, "0")}/${String(today.getFullYear()).slice(2)} – …`;
    const id = window.setTimeout(() => setDateLabel(label), 0);
    return () => window.clearTimeout(id);
  }, []);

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
                </Link>
              );
            })}
          </div>
          <Link
            href="/settings"
            title="Einstellungen"
            aria-label="Einstellungen"
            aria-current={isActive(pathname, "/settings") ? "page" : undefined}
            className={cn(
              "icon-rail__link",
              isActive(pathname, "/settings") && "icon-rail__link--active",
            )}
          >
            <Settings size={16} strokeWidth={1.25} absoluteStrokeWidth />
          </Link>
        </nav>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="top-header">
            <Link href="/" className="top-header__logo">
              Terminal°
            </Link>
            <nav className="top-header__tabs" aria-label="Bereiche">
              {TABS.map((tab) => {
                const active = isActive(pathname, tab.href);
                return (
                  <Link
                    key={tab.href}
                    href={tab.href}
                    className={cn(
                      "top-header__tab",
                      active && "top-header__tab--active",
                    )}
                  >
                    {tab.label}
                  </Link>
                );
              })}
            </nav>
            <div className="top-header__tools">
              <label className="hairline-box">
                <Search size={12} strokeWidth={1.25} aria-hidden="true" />
                <span className="sr-only">Suche</span>
                <input
                  type="search"
                  placeholder="Suche"
                  className="w-20 border-0 bg-transparent text-[12px] text-[var(--ink)] outline-none placeholder:text-[var(--ink-3)]"
                />
              </label>
              <span className="hairline-box">
                Gruppen ⌄
              </span>
              <span className="hairline-box tabular">{dateLabel}</span>
            </div>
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
