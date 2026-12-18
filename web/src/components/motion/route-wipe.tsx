"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

/**
 * Globaler Seitenübergang (Variante 4): lebt im Root-Layout,
 * damit er den Remount der AppShell überlebt.
 * Erst nach Mount (kein usePathname während Prerender).
 */
export function RouteWipe() {
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  if (!mounted) return null;
  return <RouteWipeActive />;
}

function RouteWipeActive() {
  const pathname = usePathname();
  const first = useRef(true);
  const [wipe, setWipe] = useState(false);

  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) return;
    setWipe(true);
    const t = window.setTimeout(() => setWipe(false), 220);
    return () => window.clearTimeout(t);
  }, [pathname]);

  if (!wipe) return null;
  return <div className="route-wipe" aria-hidden="true" />;
}
