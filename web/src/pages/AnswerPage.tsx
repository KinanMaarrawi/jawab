import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type AnswerResponse } from "../lib/api";
import { Frame, Header, SectionHead, SectionIntro } from "../components/Chrome";
import { Lozenge, Star } from "../components/Marks";
import { ButtonLink, Loading } from "../components/ui";
import { Failure } from "../components/states";
import { Origin, Ref, Verse } from "../components/Verse";
import { label, useUI } from "../lib/i18n";

/**
 * Scores across one answer span about 0.02, so an absolute bar renders identical blocks.
 * Stretch the observed range across most of the track: the bar shows relative standing within
 * this answer, which is the only comparison that means anything here.
 */
function barWidth(score: number, all: { score: number }[]): number {
  const scores = all.map((p) => p.score);
  const [lo, hi] = [Math.min(...scores), Math.max(...scores)];
  if (hi - lo < 1e-6) return 100;
  return Math.round(35 + 65 * ((score - lo) / (hi - lo)));
}

function Reading({ data }: { data: AnswerResponse }) {
  const { t, n } = useUI();
  return (
    <div className="border-rule rise border p-[3px]">
      <div className="bg-raised border-rule-soft border px-5 py-6 md:px-[30px] md:py-7">
        <SectionHead className="mb-3.5">{t.answer_reading}</SectionHead>
        <p
          dir="auto"
          className="text-ink-strong m-0 max-w-[56ch] text-[18px] leading-[1.58] text-pretty md:text-[20.5px]"
        >
          {data.reading}
        </p>
        <div className="border-rule-soft mt-5 flex flex-wrap items-center gap-3 border-t pt-4">
          <span className="text-ink-soft text-[13px]">
            {t.answer_builtFrom(n(data.passages.length), n(data.n_candidates))}
          </span>
          <span className="bg-rule-soft hidden h-px flex-1 sm:block" />
          <span className="flex gap-[3px]" title={`${data.confidence}/5`}>
            {Array.from({ length: 5 }, (_, i) => (
              <Lozenge
                key={i}
                size={8}
                className={i < data.confidence ? "text-accent" : "text-ink-faint/30"}
              />
            ))}
          </span>
        </div>
      </div>
    </div>
  );
}

export default function AnswerPage() {
  const { t, lang } = useUI();
  const [params] = useSearchParams();
  const q = params.get("q") ?? "";

  const [data, setData] = useState<AnswerResponse | null>(null);
  const [error, setError] = useState<unknown>(null);

  // The language at the moment the question is asked decides the language of the prose. Kept in a
  // ref, and deliberately NOT a dependency: switching language afterwards would re-run the whole
  // pipeline — another ten seconds and another paid call — to restate an answer already on screen.
  const langAtAsk = useRef(lang);
  langAtAsk.current = lang;

  useEffect(() => {
    let live = true;
    setData(null);
    setError(null);
    api
      .answer(q, langAtAsk.current)
      .then((d) => live && setData(d))
      .catch((e) => live && setError(e));
    return () => {
      live = false;
    };
  }, [q]);

  return (
    <Frame fill={!data}>
      <Header />
      <div className="border-rule relative flex items-center gap-4 border-b px-5 py-3.5 md:px-[30px]">
        <Star size={13} className="text-ink" />
        <h1
          dir="auto"
          className="text-ink-strong border-rule-soft m-0 flex-1 border-b pb-1 text-[15px] font-normal md:text-[17px]"
        >
          {q}
        </h1>
        <Link
          to="/"
          className="text-ink-faint hover:text-ink text-[12.5px] transition-colors duration-[var(--dur-base)]"
        >
          {t.answer_edit}
        </Link>
      </div>

      <div aria-live="polite" aria-atomic="true" className="contents">
        {!!error && <Failure error={error} missing={t.notFound_page} />}
        {!data && !error && <Loading title={t.answer_loading} blurb={t.answer_loadingBlurb} />}
      </div>

      {data && (
        <div className="relative grid lg:grid-cols-[1fr_322px]">
          <div className="px-5 py-8 md:px-[60px] md:py-11">
            {data.reading ? (
              <Reading data={data} />
            ) : (
              <div className="border-rule-soft bg-raised fade-in border px-5 py-4">
                <SectionHead className="mb-2">{t.answer_ranked}</SectionHead>
                <p className="text-ink-soft m-0 max-w-[56ch] text-[15px] leading-[1.6]">
                  {data.reason === "no candidates" ? t.answer_nothing : `${t.answer_noReading}.`}
                </p>
              </div>
            )}

            {data.passages.map((p, i) => (
              <article
                key={p.id}
                className="border-rule-soft rise grid grid-cols-[34px_1fr] gap-4 border-b py-7 md:grid-cols-[52px_1fr] md:gap-5"
                style={{ animationDelay: `${80 + i * 55}ms` }}
              >
                <div>
                  <div dir="ltr" className="kufi text-accent text-[19px] leading-none">
                    {p.roman}
                  </div>
                  <div className="bg-rule-soft mx-auto mt-3 h-[calc(100%-34px)] w-px" />
                </div>
                <div className="min-w-0">
                  <div className="mb-4 flex flex-wrap items-baseline gap-x-4 gap-y-1.5">
                    <Link to={`/trail/${p.ayah_ids[0]}`} className="hover:underline">
                      <Ref en={p.reference} ar={p.reference_ar} className="text-[17px] font-medium" />
                    </Link>
                    <Origin place={p.place_of_revelation} juz={p.juz_no} />
                    {p.cluster_label && (
                      <Link
                        to={`/themes/${p.cluster_id}`}
                        className="text-accent-quiet ms-auto text-[13px] hover:underline"
                      >
                        {label(lang, p.cluster_label, p.cluster_label_ar)}
                        {p.subtheme_label && (
                          <span className="text-ink-faint">
                            {" \u00b7 "}
                            {label(lang, p.subtheme_label, p.subtheme_label_ar)}
                          </span>
                        )}
                      </Link>
                    )}
                  </div>
                  {p.segments.map((s) => (
                    <Verse key={s.id} ar={s.ayah_ar} en={s.ayah_en} n={s.ayah_no_surah} />
                  ))}
                  {p.why && (
                    <div className="bg-accent-wash border-accent flex gap-3.5 border-s-2 px-4 py-3">
                      <span className="sh text-accent flex-none pt-0.5">{t.answer_why}</span>
                      <span
                        dir="auto"
                        className="text-ink-soft flex-1 text-[15px] leading-[1.55] text-pretty"
                      >
                        {p.why}
                      </span>
                    </div>
                  )}
                  <Link
                    to={`/trail/${p.ayah_ids[0]}`}
                    className="text-accent hover:text-accent-deep group mt-3 inline-flex items-center gap-1.5 text-[13.5px] transition-colors duration-[var(--dur-base)] hover:underline"
                  >
                    {t.answer_trailTo(lang === "ar" ? p.reference_ar : p.reference)}
                    <span className="arrow">&rarr;</span>
                  </Link>
                </div>
              </article>
            ))}

            {data.passages.length > 0 && (
              <div className="mt-7">
                <ButtonLink to="/">{t.answer_again}</ButtonLink>
              </div>
            )}
          </div>

          <aside className="border-rule bg-panel/50 px-5 py-8 lg:border-s md:px-[30px] md:py-11">
            <SectionIntro head={t.answer_fits} blurb={t.answer_fitsBlurb} />
            {data.passages.map((p) => (
              <div key={p.id} className="border-rule-soft flex items-center gap-3 border-b py-2.5">
                <span dir="ltr" className="kufi text-accent w-5 text-[14px]">
                  {p.roman}
                </span>
                <span dir="auto" className="flex-1 text-[13.5px] leading-tight">
                  {p.move || (lang === "ar" ? p.reference_ar : p.reference)}
                </span>
                <span className="bg-rule-soft h-[5px] w-11 flex-none" aria-hidden>
                  <span
                    className="bg-accent block h-[5px] transition-[width] duration-[var(--dur-slow)] ease-[var(--ease)]"
                    style={{ width: `${barWidth(p.score, data.passages)}%` }}
                  />
                </span>
              </div>
            ))}

            {data.near_misses.length > 0 && (
              <>
                <div className="mt-7">
                  <SectionIntro head={t.answer_missed} blurb={t.answer_missedBlurb} />
                </div>
                {data.near_misses.map((m) => (
                  <div key={m.id} className="border-rule-soft border-b border-dotted py-2.5">
                    <Link to={`/trail/${m.id.split("-")[0]}`} className="hover:underline">
                      <Ref en={m.reference} ar={m.reference_ar} className="text-[14.5px]" />
                    </Link>
                    <div dir="auto" className="text-ink-faint mt-1 text-[12.5px] leading-[1.45]">
                      {m.note}
                    </div>
                  </div>
                ))}
              </>
            )}
          </aside>
        </div>
      )}
    </Frame>
  );
}
