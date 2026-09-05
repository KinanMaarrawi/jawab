import type { Neighbor } from "../lib/api";
import { useUI } from "../lib/i18n";

const R = 138; // plot radius inside a 400-unit box, leaving room for labels outside it
const C = 200; // centre
const INNER = 0.42; // rank 1 sits here, as a fraction of R
const OUTER = 1.0; // the last rank sits here

/** The twelve-pointed star as SVG points, so the plot's centre carries the same mark as the header. */
const STAR = [
  [50, 0],
  [61.7, 27.6],
  [93.3, 25],
  [72.4, 50],
  [93.3, 75],
  [61.7, 72.4],
  [50, 100],
  [38.3, 72.4],
  [6.7, 75],
  [27.6, 50],
  [6.7, 25],
  [38.3, 27.6],
];

function starPoints(cx: number, cy: number, size: number): string {
  return STAR.map(([x, y]) => `${cx - size / 2 + (x / 100) * size},${cy - size / 2 + (y / 100) * size}`).join(" ");
}

/**
 * The neighbourhood of one verse.
 *
 * Radius is RANK, not raw similarity: cosine between two verse embeddings spans about 0.01
 * across a whole neighbourhood, so plotting it directly puts every node on one ring. The
 * figure beside each node is `closeness` — the pair's percentile against random verse pairs —
 * which is the number that actually varies and the only one shown to a reader.
 */
export function TrailPlot({
  neighbors,
  active,
  onSelect,
}: {
  neighbors: Neighbor[];
  active?: string | null;
  onSelect?: (id: string) => void;
}) {
  const { t } = useUI();
  const n = neighbors.length;
  if (n === 0) return null;

  const placed = neighbors.map((v, i) => {
    const angle = (-90 + (360 / n) * i) * (Math.PI / 180);
    const t = n === 1 ? INNER : INNER + ((OUTER - INNER) * i) / (n - 1);
    const r = R * t;
    return { v, r, x: C + r * Math.cos(angle), y: C + r * Math.sin(angle), angle };
  });

  return (
    <figure className="m-0">
      <svg
        viewBox="0 0 400 400"
        direction="ltr"
        className="mx-auto block w-full"
        role="img"
        aria-label={t.trail_head}
      >
        {/* the tick ring: 32 marks, echoing the rosette on the entry screen */}
        <g stroke="var(--rule)" strokeWidth="1" opacity="0.5">
          {Array.from({ length: 32 }, (_, i) => {
            const a = (i * 11.25 - 90) * (Math.PI / 180);
            return (
              <line
                key={i}
                x1={C + R * 1.02 * Math.cos(a)}
                y1={C + R * 1.02 * Math.sin(a)}
                x2={C + R * 1.06 * Math.cos(a)}
                y2={C + R * 1.06 * Math.sin(a)}
              />
            );
          })}
        </g>
        <circle cx={C} cy={C} r={R * 1.02} fill="none" stroke="var(--rule)" opacity="0.55" />

        {/* one guide ring per rank, so the radius reads as a step rather than a measurement */}
        {placed.map(({ v, r }) => (
          <circle
            key={`ring-${v.id}`}
            cx={C}
            cy={C}
            r={r}
            fill="none"
            stroke="var(--rule)"
            strokeDasharray="2 5"
            opacity="0.45"
          />
        ))}

        {placed.map(({ v, x, y }) => {
          const on = active === v.id;
          return (
            <g
              key={v.id}
              className={onSelect ? "cursor-pointer" : undefined}
              onClick={() => onSelect?.(v.id)}
              onMouseEnter={() => onSelect?.(v.id)}
            >
              <line
                x1={C}
                y1={C}
                x2={x}
                y2={y}
                stroke="var(--accent)"
                strokeWidth={on ? 1.6 : 1}
                opacity={on ? 0.95 : 0.5}
              />
              <polygon
                points={`${x},${y - 7} ${x + 7},${y} ${x},${y + 7} ${x - 7},${y}`}
                fill="var(--accent)"
                opacity={on ? 1 : 0.85}
                style={{
                  transformBox: "fill-box",
                  transformOrigin: "center",
                  transform: on ? "scale(1.35)" : "scale(1)",
                  transition: "transform var(--dur-base) var(--ease)",
                }}
              />
              <text
                x={x}
                y={y - 14}
                textAnchor="middle"
                className="kufi"
                fontSize="14"
                fill="var(--ink)"
                opacity={on ? 1 : 0.9}
              >
                {v.surah_no}:{v.ayah_no_surah}
              </text>
              <text x={x} y={y + 23} textAnchor="middle" fontSize="11" fill="var(--ink-faint)">
                {v.closeness.toFixed(2)}
              </text>
            </g>
          );
        })}

        <polygon points={starPoints(C, C, 28)} fill="var(--ink)" />
      </svg>
      <figcaption className="text-ink-faint mt-2 text-center text-[13px] leading-relaxed">
        {t.trail_caption}
      </figcaption>
    </figure>
  );
}
