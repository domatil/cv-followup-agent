"use client";

import { useEffect, useState } from "react";

const WORD = "Follow-Up";
const SESSION_KEY = "fut-boot-done";

function prefersReducedMotion() {
  if (typeof window === "undefined") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function readBootDone(): boolean {
  try {
    return sessionStorage.getItem(SESSION_KEY) === "1";
  } catch {
    // Preview iframes / partitioned storage can deny sessionStorage.
    return false;
  }
}

function writeBootDone() {
  try {
    sessionStorage.setItem(SESSION_KEY, "1");
  } catch {
    // Ignore - reveal still completes for this load.
  }
}

function isEmbeddedPreview() {
  try {
    return window.self !== window.top;
  } catch {
    // Cross-origin parent: treat as embedded.
    return true;
  }
}

/**
 * Hero-Variante 2 (ICOMAT): kurzer Logo-Reveal + Wisch, dann App frei.
 * Einmal pro Session; bei reduced-motion / iframe-Preview sofort weg.
 */
export function BootReveal() {
  const [phase, setPhase] = useState<"idle" | "show" | "wipe" | "done">("idle");

  useEffect(() => {
    let t1 = 0;
    let t2 = 0;
    const t0 = window.setTimeout(() => {
      if (readBootDone() || prefersReducedMotion() || isEmbeddedPreview()) {
        setPhase("done");
        return;
      }
      setPhase("show");
      t1 = window.setTimeout(() => setPhase("wipe"), 900);
      t2 = window.setTimeout(() => {
        writeBootDone();
        setPhase("done");
      }, 1400);
    }, 0);
    return () => {
      window.clearTimeout(t0);
      window.clearTimeout(t1);
      window.clearTimeout(t2);
    };
  }, []);

  if (phase === "done" || phase === "idle") return null;

  return (
    <div
      className={`boot-reveal ${phase === "wipe" ? "boot-reveal--wipe" : ""}`}
      aria-hidden="true"
    >
      <div className="boot-reveal__mark">
        {WORD.split("").map((ch, i) => (
          <span
            key={`${ch}-${i}`}
            className="boot-reveal__letter"
            style={{ animationDelay: `${i * 45}ms` }}
          >
            {ch === " " ? "\u00A0" : ch}
          </span>
        ))}
      </div>
      <p className="boot-reveal__sub">Terminal</p>
      <div className="boot-reveal__wipe" />
    </div>
  );
}
