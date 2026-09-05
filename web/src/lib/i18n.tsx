import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { toArabicDigits } from "./arabic";

/**
 * Interface language. This is not a display preference: it sets the document's direction,
 * which script leads a verse, and how numbers are written. Arabic is the default because the
 * text is Arabic — an English-first chrome around an Arabic book is the wrong way round.
 */
export type Lang = "ar" | "en";

const KEY = "lang";

const EN = {
  wordmarkGloss: "jawab",
  nav_ask: "Ask",
  nav_themes: "Themes",
  lang_ar: "العربية",
  lang_en: "English",
  theme_light: "Light",
  theme_dark: "Dark",
  theme_switch: "Colour scheme",

  ask_head: "ask in your own words",
  ask_placeholder: "patience during hardship",
  ask_submit: "Read",
  ask_label: "Ask a question",
  ask_examples: [
    "I can't stop worrying about the future",
    "how to be good to my parents",
    "what happens after we die",
    "forgiving someone who hurt me",
  ],

  answer_edit: "Edit",
  answer_reading: "the reading",
  answer_builtFrom: (used: string, total: string) =>
    `built from ${used} of ${total} passages considered`,
  answer_fits: "how it fits together",
  answer_fitsBlurb: "What each passage above adds, in the order they are read.",
  answer_missed: "near, but left out",
  answer_missedBlurb: "Verses that came close but were not used, and why.",
  answer_why: "why",
  answer_again: "Ask another question",
  answer_ranked: "ranked passages",
  answer_noReading: "Showing the closest passages in order. The reading is unavailable",
  answer_nothing: "Nothing in the collection came close to this question.",
  answer_trailTo: (ref: string) => `Find verses close in meaning to ${ref}`,
  answer_loading: "Reading",
  answer_loadingBlurb: "Finding the passages that answer this, then working out how they fit.",

  trail_head: "closest in meaning",
  trail_blurb:
    "The verses closest in meaning to this one, out of all 6,236 — found by meaning, not by shared words. Each says what it has in common with the verse above. Open any of them to carry on from there.",
  trail_common: "in common —",
  trail_caption:
    "The closest verse sits nearest the centre. The number says how close the two are compared with any two verses picked at random.",
  trail_unfiltered:
    "Unfiltered nearest neighbours. Closeness here follows phrasing as much as meaning, so these are noisier than usual.",
  trail_loading: "Finding the closest verses",

  themes_loading: "Loading themes",
  themes_all: "All themes",
  themes_subthemes: (n: string) => `${n} subthemes`,
  themes_meccan: (n: string) => `${n}% Meccan`,
  theme_within: "within this theme",
  theme_everything: "Everything",
  theme_nearest: "nearest themes",
  theme_nearestBlurb: "Ordered by closeness. The order is meaningful; the distances are not.",
  theme_verses: "verses in this theme",
  theme_prev: "Previous",
  theme_next: "Next",
  theme_range: (a: string, b: string, t: string) => `${a}–${b} of ${t}`,
  theme_count: (n: string) => `${n} verses`,
  theme_also: (n: string) => `${n} also here from other themes`,

  meccan: "Meccan",
  medinan: "Medinan",
  juz: (n: string) => `juz ${n}`,
  error: "Could not load",
  error_offline: "Cannot reach the index. It may be starting up — try again in a moment.",
  error_rateLimited: "That is a lot of questions in one hour. Try again shortly.",
  notFound_title: "Nothing here",
  notFound_page: "That page does not exist.",
  notFound_verse: "There is no such verse. References run from 1:1 to 114:6.",
  notFound_theme: "There is no such theme.",
  notFound_home: "Ask a question",
  notFound_themes: "Browse the themes",
  skip: "Skip to content",
  page_ask: "Ask",
  page_answer: "Answer",
  page_themes: "Themes",
};

// Arabic is not a translation of the English above: several strings were restructured so
// they read as Arabic first (number agreement that no single noun form satisfies, and
// collocations that a literal rendering gets wrong).
const AR: typeof EN = {
  wordmarkGloss: "jawab",
  nav_ask: "اسأل",
  nav_themes: "المواضيع",
  lang_ar: "العربية",
  lang_en: "English",
  theme_light: "فاتح",
  theme_dark: "داكن",
  theme_switch: "المظهر",

  ask_head: "اسأل بكلماتك",
  ask_placeholder: "الصبر على المصائب",
  ask_submit: "اقرأ",
  ask_label: "اطرح سؤالًا",
  ask_examples: ["كيف أتوكل على الله؟", "بر الوالدين", "ماذا يحدث بعد الموت", "الصبر على المصائب"],

  answer_edit: "تعديل",
  answer_reading: "القراءة",
  answer_builtFrom: (used, total) => `اختيرت ${used} مقاطع من أصل ${total} مقطعًا`,
  answer_fits: "كيف يتّصل بعضها ببعض",
  answer_fitsBlurb: "ما يضيفه كل مقطع أعلاه، بترتيب قراءته.",
  answer_missed: "قريبة ولم تُدرج",
  answer_missedBlurb: "آيات كانت قريبة ولم تدخل القراءة، وسبب ذلك.",
  answer_why: "السبب",
  answer_again: "اسأل سؤالًا آخر",
  answer_ranked: "المقاطع الأقرب",
  answer_noReading: "هذه أقرب المقاطع مرتّبة. القراءة غير متاحة",
  answer_nothing: "لا شيء في المجموعة قريب من هذا السؤال.",
  answer_trailTo: (ref) => `آيات قريبة من ${ref} في المعنى`,
  answer_loading: "جارٍ القراءة",
  answer_loadingBlurb: "نبحث عن المقاطع التي تجيب، ثم نتبيّن كيف يتّصل بعضها ببعض.",

  trail_head: "الأقرب في المعنى",
  trail_blurb: "الآيات الأقرب معنًى إلى هذه الآية من بين ٦٢٣٦ آية — بالمعنى لا باللفظ. تحت كل آية ما تشترك فيه مع الآية أعلاه، وافتح أيّها شئت لتتابع منها.",
  trail_common: "المشترك —",
  trail_caption: "الآية الأقرب تقع قرب المركز. والرقم يبيّن مقدار القرب بينهما قياسًا بآيتين تُختاران عشوائيًا.",
  trail_unfiltered: "أقرب الآيات دون تنقية. القرب هنا يتبع اللفظ بقدر ما يتبع المعنى، فالنتائج أكثر تشويشًا من المعتاد.",
  trail_loading: "جارٍ البحث عن أقرب الآيات",

  themes_loading: "جارٍ تحميل المواضيع",
  themes_all: "كل المواضيع",
  themes_subthemes: (n) => `المواضيع الفرعية: ${n}`,
  themes_meccan: (n) => `${n}٪ مكية`,
  theme_within: "ضمن هذا الموضوع",
  theme_everything: "الكل",
  theme_nearest: "أقرب المواضيع",
  theme_nearestBlurb: "مرتّبة من الأقرب. الترتيب وحده ما يُعتدّ به، لا المسافات.",
  theme_verses: "آيات هذا الموضوع",
  theme_prev: "السابق",
  theme_next: "التالي",
  theme_range: (a, b, t) => `${a}–${b} من ${t}`,
  theme_count: (n) => `${n} آية`,
  theme_also: (n) => `${n} من مواضيع أخرى ترد هنا أيضًا`,

  meccan: "مكية",
  medinan: "مدنية",
  juz: (n) => `الجزء ${n}`,
  error: "تعذّر التحميل",
  error_offline: "تعذّر الوصول إلى الفهرس. قد يكون قيد التشغيل، حاول بعد قليل.",
  error_rateLimited: "أسئلة كثيرة في ساعة واحدة. حاول بعد قليل.",
  notFound_title: "لا شيء هنا",
  notFound_page: "هذه الصفحة غير موجودة.",
  notFound_verse: "لا توجد آية بهذا الرقم. المراجع تمتد من ١:١ إلى ١١٤:٦.",
  notFound_theme: "لا يوجد موضوع بهذا الرقم.",
  notFound_home: "اطرح سؤالًا",
  notFound_themes: "تصفّح المواضيع",
  skip: "تخطَّ إلى المحتوى",
  page_ask: "اسأل",
  page_answer: "الجواب",
  page_themes: "المواضيع",
};

type Strings = typeof EN;

interface UI {
  lang: Lang;
  setLang: (l: Lang) => void;
  dir: "rtl" | "ltr";
  t: Strings;
  /** Arabic-Indic digits and Arabic grouping when the interface is Arabic. */
  n: (value: number) => string;
}

const Ctx = createContext<UI | null>(null);

function stored(): Lang {
  try {
    return localStorage.getItem(KEY) === "en" ? "en" : "ar";
  } catch {
    return "ar";
  }
}

export function LangProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLang] = useState<Lang>(stored);

  useEffect(() => {
    const el = document.documentElement;
    el.lang = lang;
    el.dir = lang === "ar" ? "rtl" : "ltr";
    try {
      localStorage.setItem(KEY, lang);
    } catch {
      /* private browsing: the choice just does not persist */
    }
  }, [lang]);

  const value = useMemo<UI>(
    () => ({
      lang,
      setLang,
      dir: lang === "ar" ? "rtl" : "ltr",
      t: lang === "ar" ? AR : EN,
      n: (v) => (lang === "ar" ? toArabicDigits(v) : v.toLocaleString("en")),
    }),
    [lang],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/**
 * Themes and subthemes carry an English name and an Arabic one. Pick by interface language,
 * falling back to English so a newly-clustered group with no Arabic name yet still renders.
 */
export function label(
  lang: Lang,
  en: string | null | undefined,
  ar: string | null | undefined,
): string {
  return (lang === "ar" ? ar || en : en) ?? "";
}

export function useUI(): UI {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useUI must be used inside <LangProvider>");
  return ctx;
}
