import { AppShell } from "@/components/app-shell";
import { ArrowLink } from "@/components/motion/arrow-link";

/** 404-Variante 6: Fallende 4er und 0er - minimal, aktenklar. */
export default function NotFound() {
  const cascade = Array.from({ length: 14 }, (_, i) => (i % 2 === 0 ? "4" : "0"));

  return (
    <AppShell>
      <div className="relative overflow-hidden py-16 sm:py-24">
        <div className="fall-404" aria-hidden="true">
          {cascade.map((digit, i) => (
            <span
              key={`${digit}-${i}`}
              className="fall-404__digit"
              style={{
                left: `${(i * 17) % 100}%`,
                animationDelay: `${(i % 8) * 0.35}s`,
                animationDuration: `${6 + (i % 5)}s`,
              }}
            >
              {digit}
            </span>
          ))}
        </div>
        <div className="relative z-10 mx-auto max-w-md space-y-4 text-center">
          <p className="text-xs tracking-[0.2em] text-[var(--terminal-muted)] uppercase">
            Nicht gefunden
          </p>
          <h1 className="text-[length:var(--type-2xl)] font-semibold tracking-tight">
            404
          </h1>
          <p className="text-sm text-[var(--terminal-muted)]">
            Diese Seite gibt es im Terminal nicht. Zurück zur Queue.
          </p>
          <div className="flex justify-center">
            <ArrowLink href="/">Zum Dashboard</ArrowLink>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
