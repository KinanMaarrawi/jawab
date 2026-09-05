/**
 * The control vocabulary. Every button, toggle and loading state in the app comes from here,
 * so nothing is one-off. If a screen needs something new, add a variant rather than a bespoke
 * className — mismatched controls were the main thing wrong with the first pass.
 */
import { Link } from "react-router-dom";

type Variant = "primary" | "secondary" | "quiet";

// Press feedback on everything clickable: the control moves under the pointer rather than
// waiting for the page to respond, which is most of what makes an interface feel reactive.
const BASE =
  "inline-flex items-center gap-2 whitespace-nowrap transition-[background-color,color,border-color,opacity,transform] duration-[var(--dur-base)] ease-[var(--ease-back)] active:scale-[0.97] disabled:cursor-not-allowed disabled:active:scale-100";

const VARIANT: Record<Variant, string> = {
  primary: "bg-ink text-paper px-[18px] py-2.5 text-[14.5px] hover:opacity-85 disabled:opacity-30",
  secondary:
    "border border-rule text-ink-strong px-[18px] py-2.5 text-[14.5px] hover:border-ink hover:bg-accent-wash disabled:text-ink-faint/40 disabled:hover:border-rule disabled:hover:bg-transparent",
  quiet:
    "text-accent hover:text-accent-deep text-[13.5px] disabled:text-ink-faint/35 disabled:hover:text-ink-faint/35",
};

export function Button({
  variant = "secondary",
  className = "",
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return <button {...rest} className={`${BASE} ${VARIANT[variant]} ${className}`} />;
}

export function ButtonLink({
  to,
  variant = "secondary",
  className = "",
  children,
}: {
  to: string;
  variant?: Variant;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <Link to={to} className={`${BASE} ${VARIANT[variant]} ${className}`}>
      {children}
    </Link>
  );
}

/** Two or more mutually exclusive choices in one bordered strip. Used for language and scheme. */
export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { value: T; label: React.ReactNode; title?: string; lang?: string }[];
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <div className="border-rule flex border" role="group" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.value}
          onClick={() => onChange(o.value)}
          aria-pressed={value === o.value}
          title={o.title}
          lang={o.lang}
          className={`px-3 py-1.5 text-[12.5px] transition-[background-color,color,transform] duration-[var(--dur-base)] ease-[var(--ease-back)] active:scale-[0.94] ${
            value === o.value ? "bg-ink text-paper" : "text-ink-faint hover:text-ink"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** A block standing in for content that has not arrived. Never used for text that is simply empty. */
export function Skeleton({
  className = "",
  style,
}: {
  className?: string;
  style?: React.CSSProperties;
}) {
  return <div aria-hidden className={`shimmer ${className}`} style={style} />;
}

/**
 * Loading copy plus a slowly filling rule. The rule is a rhythm, not a progress bar: the wait
 * is one request whose duration is not known in advance, and a fake percentage would be a lie.
 */
export function Loading({ title, blurb }: { title: string; blurb?: string }) {
  return (
    <div className="fade-in px-5 py-14 md:px-[60px] md:py-20">
      <p className="text-ink m-0 text-[19px] leading-snug">
        {title}
        <span className="ellipsis" aria-hidden />
      </p>
      {blurb && (
        <p className="text-ink-faint mt-2 max-w-[46ch] text-[14.5px] leading-[1.6]">{blurb}</p>
      )}
      <div className="bg-rule-soft mt-6 h-px w-full max-w-[380px] overflow-hidden">
        <div className="bg-accent sweep h-px w-1/3" />
      </div>
    </div>
  );
}
