"use client";

import { useEffect, useRef } from "react";

export type DotMatrixBucket = {
  /** 0–1 relative density for this column band */
  density: number;
  label?: string;
  /** position 0–1 along the axis for the category marker */
  position?: number;
};

type Props = {
  /** Values summing conceptually to a distribution; normalized internally */
  values: number[];
  markers?: Array<{ label: string; position: number }>;
  height?: number;
  className?: string;
};

/**
 * Signature A: point-matrix distribution (3px dots, 2px gap), dithered density.
 */
export function DotMatrix({
  values,
  markers = [],
  height = 56,
  className,
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const reduce =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const cssW = canvas.clientWidth || 640;
    const cssH = height;
    canvas.width = Math.floor(cssW * dpr);
    canvas.height = Math.floor(cssH * dpr);
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);

    const dot = 3;
    const gap = 2;
    const pitch = dot + gap;
    const cols = Math.max(1, Math.floor((cssW + gap) / pitch));
    const rows = Math.max(1, Math.floor((cssH + gap) / pitch));

    const total = values.reduce((a, b) => a + b, 0) || 1;
    const weights = values.map((v) => v / total);

    // Map each column to a density 0–1 via interpolated distribution
    const dens = new Array<number>(cols).fill(0);
    let cursor = 0;
    for (let i = 0; i < weights.length; i++) {
      const span = Math.max(1, Math.round(weights[i] * cols));
      for (let c = 0; c < span && cursor < cols; c++, cursor++) {
        // Peak in band center, fall off to edges of band
        const t = span <= 1 ? 0.5 : c / (span - 1);
        const peak = 1 - Math.abs(t - 0.5) * 1.2;
        dens[cursor] = Math.max(0.05, Math.min(1, peak * (0.35 + weights[i] * 2.2)));
      }
    }
    while (cursor < cols) {
      dens[cursor++] = 0.08;
    }

    const ink = "#0A0A0A";
    const drawCol = (c: number) => {
      const density = dens[c];
      const filled = Math.round(density * rows);
      for (let r = 0; r < rows; r++) {
        const fromBottom = rows - 1 - r;
        const x = c * pitch;
        const y = fromBottom * pitch;
        // Dither: thinner/skip dots in transition zones
        const rank = r / rows;
        if (rank > density) {
          if ((c + r) % 3 !== 0) continue;
          ctx.globalAlpha = 0.35;
          ctx.beginPath();
          ctx.arc(x + dot / 2, y + dot / 2, Math.max(0.8, dot * 0.35), 0, Math.PI * 2);
          ctx.fillStyle = ink;
          ctx.fill();
          ctx.globalAlpha = 1;
          continue;
        }
        if (r >= filled - 1 && density < 0.85 && (c + r) % 2 === 0) {
          ctx.globalAlpha = 0.55;
        }
        ctx.beginPath();
        ctx.arc(x + dot / 2, y + dot / 2, dot / 2, 0, Math.PI * 2);
        ctx.fillStyle = ink;
        ctx.fill();
        ctx.globalAlpha = 1;
      }
    };

    if (reduce) {
      for (let c = 0; c < cols; c++) drawCol(c);
      return;
    }

    let col = 0;
    const start = performance.now();
    const duration = 500;
    let raf = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      const target = Math.floor(t * cols);
      while (col <= target && col < cols) {
        drawCol(col);
        col++;
      }
      if (col < cols) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [values, height]);

  return (
    <div className={className}>
      {markers.length > 0 ? (
        <div className="relative mb-2 h-4">
          {markers.map((m) => (
            <span
              key={m.label}
              className="type-micro absolute -translate-x-1/2 whitespace-nowrap"
              style={{ left: `${m.position * 100}%` }}
            >
              • {m.label}
            </span>
          ))}
        </div>
      ) : null}
      <canvas
        ref={canvasRef}
        className="block w-full"
        style={{ height }}
        aria-hidden="true"
      />
      <div className="mt-2 flex justify-between border-t border-[var(--line)] pt-1">
        {[0, 25, 50, 75, 100].map((n) => (
          <span key={n} className="type-micro tabular relative">
            <span
              className="absolute -top-1 left-1/2 h-1 w-px -translate-x-1/2 bg-[var(--ink-3)]"
              aria-hidden="true"
            />
            {n}%
          </span>
        ))}
      </div>
    </div>
  );
}
