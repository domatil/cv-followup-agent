"use client";

import { useId, useMemo, useState } from "react";
import { FloatingCard } from "@/components/swiss/floating-card";

export type TrendPoint = {
  label: string;
  value: number;
  date?: string;
};

export type TrendBand = {
  fromIndex: number;
  toIndex: number;
  label?: string;
};

type Props = {
  title: string;
  points: TrendPoint[];
  bands?: TrendBand[];
  seriesTabs?: string[];
  activeSeries?: number;
  onSeriesChange?: (index: number) => void;
  annotation?: string;
  height?: number;
};

export function TrendChart({
  title,
  points,
  bands = [],
  seriesTabs = ["Alle Ø"],
  activeSeries = 0,
  onSeriesChange,
  annotation,
  height = 180,
}: Props) {
  const patternId = useId().replace(/:/g, "");
  const [hover, setHover] = useState<number | null>(null);
  const [card, setCard] = useState<{
    x: number;
    y: number;
    point: TrendPoint;
  } | null>(null);

  const { path, min, max, stems } = useMemo(() => {
    if (points.length === 0) {
      return { path: "", min: 0, max: 1, stems: [] as number[] };
    }
    const vals = points.map((p) => p.value);
    const lo = Math.min(...vals);
    const hi = Math.max(...vals);
    const minV = lo === hi ? lo - 1 : lo;
    const maxV = lo === hi ? hi + 1 : hi;
    const w = 100;
    const h = 100;
    const coords = points.map((p, i) => {
      const x = points.length === 1 ? 0 : (i / (points.length - 1)) * w;
      const y = h - ((p.value - minV) / (maxV - minV)) * h;
      return { x, y };
    });
    const d = coords
      .map((c, i) => `${i === 0 ? "M" : "L"} ${c.x.toFixed(2)} ${c.y.toFixed(2)}`)
      .join(" ");
    return {
      path: d,
      min: minV,
      max: maxV,
      stems: coords.map((c) => c.x),
    };
  }, [points]);

  const yTicks = useMemo(() => {
    const mid = (min + max) / 2;
    return [max, mid, min];
  }, [min, max]);

  return (
    <section className="relative">
      <div className="mb-3 flex items-end justify-between gap-4">
        <h2 className="type-section">{title}</h2>
        <div className="time-tabs" role="tablist" aria-label="Vergleich">
          {seriesTabs.map((tab, i) => (
            <button
              key={tab}
              type="button"
              role="tab"
              aria-selected={i === activeSeries}
              onClick={() => onSeriesChange?.(i)}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      <div className="relative" style={{ height }}>
        <svg
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          className="h-full w-full overflow-visible"
          role="img"
          aria-label={title}
        >
          <defs>
            <pattern
              id={`hatch-${patternId}`}
              width="4"
              height="4"
              patternUnits="userSpaceOnUse"
              patternTransform="rotate(45)"
            >
              <line
                x1="0"
                y1="0"
                x2="0"
                y2="4"
                stroke="var(--blue)"
                strokeOpacity="0.15"
                strokeWidth="1"
              />
            </pattern>
          </defs>

          {bands.map((b, i) => {
            const x0 =
              points.length <= 1
                ? 0
                : (b.fromIndex / (points.length - 1)) * 100;
            const x1 =
              points.length <= 1 ? 100 : (b.toIndex / (points.length - 1)) * 100;
            return (
              <g key={`band-${i}`}>
                <rect
                  x={x0}
                  y={0}
                  width={Math.max(0.5, x1 - x0)}
                  height={100}
                  fill={`url(#hatch-${patternId})`}
                  stroke="var(--blue)"
                  strokeWidth={0.15}
                  vectorEffect="non-scaling-stroke"
                />
              </g>
            );
          })}

          {stems.map((x, i) => (
            <line
              key={`stem-${i}`}
              x1={x}
              y1={0}
              x2={x}
              y2={100}
              stroke="var(--line)"
              strokeWidth={0.15}
              vectorEffect="non-scaling-stroke"
            />
          ))}

          {path ? (
            <path
              d={path}
              fill="none"
              stroke="var(--ink)"
              strokeWidth={1}
              vectorEffect="non-scaling-stroke"
            />
          ) : null}

          {points.map((p, i) => {
            const x =
              points.length === 1 ? 0 : (i / (points.length - 1)) * 100;
            const y =
              100 - ((p.value - min) / (max - min || 1)) * 100;
            return (
              <circle
                key={`pt-${i}`}
                cx={x}
                cy={y}
                r={hover === i ? 1.2 : 0.7}
                fill="var(--ink)"
                className="cursor-pointer"
                onMouseEnter={() => setHover(i)}
                onMouseLeave={() => setHover(null)}
                onClick={(e) => {
                  const rect = (
                    e.currentTarget.ownerSVGElement as SVGSVGElement
                  ).getBoundingClientRect();
                  setCard({
                    x: e.clientX - rect.left,
                    y: e.clientY - rect.top,
                    point: p,
                  });
                }}
              />
            );
          })}
        </svg>

        <div className="pointer-events-none absolute inset-y-0 right-0 flex flex-col justify-between py-1 pl-2 text-right">
          {yTicks.map((t, i) => (
            <span key={i} className="type-micro tabular">
              {Math.round(t)}
            </span>
          ))}
        </div>

        {annotation ? (
          <p className="pointer-events-none absolute top-2 left-[40%] type-micro text-[var(--ink)]">
            {annotation}
          </p>
        ) : null}

        {card ? (
          <div
            className="absolute z-10"
            style={{
              left: Math.min(card.x, 280),
              top: Math.max(0, card.y - 20),
            }}
          >
            <FloatingCard
              tag="Ereignis"
              title={card.point.label}
              body={`${card.point.value} Aktivitäten${
                card.point.date ? ` · ${card.point.date}` : ""
              }`}
              linkLabel="Zu den Bewerbungen"
              href="/pipeline"
              onClose={() => setCard(null)}
            />
          </div>
        ) : null}
      </div>

      <div className="mt-2 flex justify-between">
        {points.map((p) => (
          <span key={p.label} className="type-micro">
            {p.label}
          </span>
        ))}
      </div>
    </section>
  );
}
