/** The drawn marks. One motif — a twelve-pointed star — at three sizes, plus the closing band. */

export function Star({ size = 13, className = "" }: { size?: number; className?: string }) {
  return (
    <span
      aria-hidden
      className={`star inline-block flex-none bg-current ${className}`}
      style={{ width: size, height: size }}
    />
  );
}

export function Lozenge({ size = 8, className = "" }: { size?: number; className?: string }) {
  return (
    <span
      aria-hidden
      className={`lozenge inline-block flex-none bg-current ${className}`}
      style={{ width: size, height: size }}
    />
  );
}

/**
 * A 32-spoke rosette bled off the corner, masked to fade before its edge.
 * Purely atmospheric, so it is hidden from assistive tech and from narrow viewports
 * where it would crowd the text rather than sit behind it.
 */
export function Rosette({
  size = 1020,
  style,
}: {
  size?: number;
  style?: React.CSSProperties;
}) {
  const spoke = "color-mix(in oklab, var(--ink) 15%, transparent)";
  const ring = "color-mix(in oklab, var(--ink) 12%, transparent)";
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute hidden rounded-full md:block"
      style={{
        width: size,
        height: size,
        backgroundImage: `repeating-conic-gradient(from 0deg, ${spoke} 0 .1deg, transparent .1deg 11.25deg),
                          repeating-radial-gradient(circle, ${ring} 0 1px, transparent 1px 51px)`,
        WebkitMaskImage:
          "radial-gradient(circle, #000 24%, rgba(0,0,0,.35) 58%, transparent 74%)",
        maskImage: "radial-gradient(circle, #000 24%, rgba(0,0,0,.35) 58%, transparent 74%)",
        ...style,
      }}
    />
  );
}
