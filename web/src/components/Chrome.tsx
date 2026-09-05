import { Link, NavLink } from "react-router-dom";
import { Star } from "./Marks";
import { Segmented } from "./ui";
import { useTheme } from "../lib/theme";
import { useUI } from "../lib/i18n";

/** A bordered plate on the ground. Every screen is one of these; its border is what closes it. */
export function Frame({
  children,
  className = "",
  hatch = true,
  fill = false,
}: {
  children: React.ReactNode;
  className?: string;
  hatch?: boolean;
  /** Stretch to the fold. For screens with too little content to reach it on their own. */
  fill?: boolean;
}) {
  return (
    <div
      className={`frame ${hatch ? "hatch" : ""} ${fill ? "flex min-h-[calc(100vh-3rem)] flex-col md:min-h-[calc(100vh-5.5rem)]" : ""} ${className}`}
    >
      <div className={fill ? "flex flex-1 flex-col" : undefined}>{children}</div>
    </div>
  );
}

export function SectionHead({
  children,
  className = "",
  id,
}: {
  children: React.ReactNode;
  className?: string;
  id?: string;
}) {
  return (
    <p id={id} className={`sh ${className}`}>
      {children}
    </p>
  );
}

/** A section header with the one-line explanation of what the section is. */
export function SectionIntro({ head, blurb }: { head: string; blurb: string }) {
  return (
    <>
      <SectionHead className="mb-1">{head}</SectionHead>
      <p className="text-ink-faint mb-4 text-[12.5px] leading-[1.45]">{blurb}</p>
    </>
  );
}

/** Half-filled disc: the conventional mark for a light/dark control, and it needs no words. */
function SchemeMark({ dark }: { dark: boolean }) {
  return (
    <svg viewBox="0 0 16 16" className="size-[14px]" aria-hidden>
      <circle cx="8" cy="8" r="7" fill="none" stroke="currentColor" strokeWidth="1.4" />
      <path
        d={dark ? "M8 1a7 7 0 0 0 0 14z" : "M8 1a7 7 0 0 1 0 14z"}
        fill="currentColor"
      />
    </svg>
  );
}

export function Wordmark({ compact = false }: { compact?: boolean }) {
  const { t } = useUI();
  return (
    <Link to="/" className="group flex items-center gap-3" aria-label="Jawab">
      <Star
        size={compact ? 13 : 15}
        className="text-ink transition-transform duration-[var(--dur-base)] ease-[var(--ease-back)] group-hover:rotate-[30deg] group-active:scale-90"
      />
      <span lang="ar" dir="rtl" className="kufi text-ink text-[22px] leading-none font-medium">
        جواب
      </span>
      {!compact && (
        <span className="text-ink-faint pt-0.5 text-[12px] tracking-[0.3em] lowercase">
          {t.wordmarkGloss}
        </span>
      )}
    </Link>
  );
}

export function Header({ children }: { children?: React.ReactNode }) {
  const [theme, toggle] = useTheme();
  const { lang, setLang, t } = useUI();

  const nav = ({ isActive }: { isActive: boolean }) =>
    `relative py-1 text-[13px] transition-colors duration-[var(--dur-base)] ease-[var(--ease)] after:absolute after:inset-x-0 after:-bottom-0.5 after:h-px after:origin-center after:scale-x-0 after:bg-ink after:transition-transform after:duration-[var(--dur-base)] after:ease-[var(--ease)] hover:after:scale-x-100 ${
      isActive ? "text-ink after:scale-x-100" : "text-ink-faint hover:text-ink"
    }`;

  return (
    <header className="border-rule relative flex flex-wrap items-center justify-between gap-4 border-b px-5 py-3.5 md:px-[30px] md:py-4">
      <Wordmark />
      {children}
      <nav className="flex items-center gap-5">
        <NavLink to="/" end className={nav}>
          {t.nav_ask}
        </NavLink>
        <NavLink to="/themes" className={nav}>
          {t.nav_themes}
        </NavLink>
        <Segmented
          label="Language"
          value={lang}
          onChange={setLang}
          options={[
            { value: "ar", label: t.lang_ar, lang: "ar" },
            { value: "en", label: t.lang_en, lang: "en" },
          ]}
        />
        <button
          onClick={toggle}
          title={t.theme_switch}
          aria-label={`${t.theme_switch}: ${theme === "dark" ? t.theme_light : t.theme_dark}`}
          className="border-rule text-ink-faint hover:text-ink hover:border-ink flex items-center border px-3 py-[7px] transition-[color,border-color,transform] duration-[var(--dur-base)] ease-[var(--ease-back)] active:scale-[0.94]"
        >
          <SchemeMark dark={theme === "dark"} />
        </button>
      </nav>
    </header>
  );
}
