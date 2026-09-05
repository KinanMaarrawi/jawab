import { useUI } from "../lib/i18n";
import { toArabicDigits } from "../lib/arabic";

/**
 * One verse. The Arabic is the text; the English is a translation of it, so the Arabic is always
 * the larger of the two regardless of interface language. Switching the interface to English
 * changes the chrome around the verse, not which script is the subject.
 */
export function Verse({
  ar,
  en,
  n,
  size = "base",
}: {
  ar: string;
  en: string;
  n?: number;
  size?: "base" | "large";
}) {
  const arCls =
    size === "large"
      ? "arabic text-ink text-[30px] md:text-[42px]"
      : "arabic text-ink text-[24px] md:text-[31px]";

  return (
    <>
      <p lang="ar" dir="rtl" className={`${arCls} mb-2.5`}>
        {ar}
        {n !== undefined && (
          <span className="text-ink-faint me-2 align-middle text-[0.55em]">
            ﴿{toArabicDigits(n)}﴾
          </span>
        )}
      </p>
      <p
        lang="en"
        dir="ltr"
        className="text-ink-soft mb-4 max-w-[70ch] text-[15px] leading-[1.62] text-pretty md:text-[16.5px]"
      >
        {en}
      </p>
    </>
  );
}

/** Where and when a verse was revealed. Meccan and Medinan are colour-coded consistently. */
export function Origin({ place, juz }: { place: string; juz: number }) {
  const { t, n } = useUI();
  const meccan = place.toLowerCase().startsWith("mecc");
  return (
    <span className="sh flex items-center gap-1.5">
      <span
        aria-hidden
        className={`lozenge inline-block size-[6px] ${meccan ? "bg-meccan" : "bg-medinan"}`}
      />
      {meccan ? t.meccan : t.medinan} · {t.juz(n(juz))}
    </span>
  );
}

/**
 * A verse reference. Arabic gets the Arabic surah name and Arabic-Indic digits; English gets the
 * romanised name. Either way the reference itself runs left to right — "2:255" is read that way
 * in both scripts — so it is isolated from the surrounding paragraph direction.
 */
export function Ref({
  en,
  ar,
  className = "",
}: {
  en: string;
  ar?: string | null;
  className?: string;
}) {
  const { lang } = useUI();
  const text = lang === "ar" && ar ? ar : en;
  return (
    <span dir="ltr" lang={lang === "ar" && ar ? "ar" : "en"} className={`kufi ${className}`}>
      {text}
    </span>
  );
}

/** Builds both references from an ayah, which carries the parts rather than a ready-made string. */
export function ayahRef(a: {
  surah_name_roman: string;
  surah_name_ar: string;
  surah_no: number;
  ayah_no_surah: number;
}): { en: string; ar: string } {
  const nums = `${a.surah_no}:${a.ayah_no_surah}`;
  return {
    en: `${a.surah_name_roman} ${nums}`,
    ar: `${a.surah_name_ar} ${nums}`.replace(/[0-9]/g, (d) => "٠١٢٣٤٥٦٧٨٩"[Number(d)]),
  };
}
