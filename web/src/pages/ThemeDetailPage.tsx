import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type AyatPage, type ClusterDetail } from "../lib/api";
import { Frame, Header, SectionHead } from "../components/Chrome";
import { Button, Loading } from "../components/ui";
import { Failure } from "../components/states";
import { ayahRef, Origin, Ref, Verse } from "../components/Verse";
import { label, useUI } from "../lib/i18n";

const PAGE = 20;

export default function ThemeDetailPage() {
  const { id = "" } = useParams();
  const { t, n, lang } = useUI();
  const [theme, setTheme] = useState<ClusterDetail | null>(null);
  const [page, setPage] = useState<AyatPage | null>(null);
  const [sub, setSub] = useState<string | null>(null);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    setTheme(null);
    setSub(null);
    setOffset(0);
    api.cluster(id).then(setTheme).catch(setError);
  }, [id]);

  useEffect(() => {
    setPage(null);
    api
      .clusterAyat(id, { offset, limit: PAGE, subtheme: sub })
      .then(setPage)
      .catch(setError);
  }, [id, sub, offset]);

  const pick = (next: string | null) => {
    setSub(next);
    setOffset(0);
  };

  const subRow = (active: boolean) =>
    `border-rule-soft flex w-full items-center gap-3 border-b py-2.5 text-start transition-[color,transform] duration-[var(--dur-fast)] ease-[var(--ease-back)] hover:translate-x-0.5 active:scale-[0.98] rtl:hover:-translate-x-0.5 ${
      active ? "text-ink" : "text-ink-soft hover:text-ink"
    }`;

  return (
    <Frame fill={!theme}>
      <Header />
      {!!error && !theme && <Failure error={error} missing={t.notFound_theme} />}
      {!theme && !error && <Loading title={t.themes_loading} />}

      {theme && (
        <div className="fade-in">
          <div className="border-rule relative border-b px-5 py-8 md:px-[60px] md:py-11">
            <Link
              to="/themes"
              className="sh hover:text-ink group mb-4 inline-flex items-center gap-2 transition-colors duration-[var(--dur-base)]"
            >
              <span className="arrow arrow-back">&larr;</span> {t.themes_all}
            </Link>
            <h1 className="kufi m-0 text-[26px] leading-tight font-medium md:text-[31px]">
              {label(lang, theme.label, theme.label_ar)}
            </h1>
            {(lang === "ar" ? theme.description_ar || theme.description : theme.description) && (
              <p
                dir="auto"
                className="text-ink-soft mt-3 max-w-[62ch] text-[16px] leading-[1.6] text-pretty"
              >
                {lang === "ar" ? theme.description_ar || theme.description : theme.description}
              </p>
            )}
            <div className="text-ink-soft mt-5 flex flex-wrap gap-x-10 gap-y-2 text-[13.5px]">
              <span>{t.theme_count(n(theme.size))}</span>
              <span>{t.themes_meccan(n(Math.round(theme.meccan_share * 100)))}</span>
              {theme.n_also > 0 && <span>{t.theme_also(n(theme.n_also))}</span>}
            </div>
          </div>

          <div className="relative grid lg:grid-cols-[1fr_322px]">
            <div className="px-5 py-8 md:px-[60px] md:py-10">
              <SectionHead className="mb-5">
                {sub
                  ? label(
                      lang,
                      theme.subthemes.find((s) => s.id === sub)?.label,
                      theme.subthemes.find((s) => s.id === sub)?.label_ar,
                    )
                  : t.theme_verses}
                {page && ` · ${n(page.total)}`}
              </SectionHead>
              {!page && <Loading title={t.themes_loading} />}
              {page &&
                page.ayat.map((v, i) => (
                  <article
                    key={v.id}
                    className="border-rule-soft rise border-b py-5"
                    style={{ animationDelay: `${Math.min(i, 10) * 28}ms` }}
                  >
                    <div className="mb-3 flex flex-wrap items-baseline gap-x-4 gap-y-1.5">
                      <Link to={`/trail/${v.id}`} className="hover:underline">
                        <Ref {...ayahRef(v)} className="text-[16px] font-medium" />
                      </Link>
                      <Origin place={v.place_of_revelation} juz={v.juz_no} />
                      {v.subtheme_label && !sub && (
                        <span className="text-accent-quiet ms-auto text-[13px]">
                          {label(lang, v.subtheme_label, v.subtheme_label_ar)}
                        </span>
                      )}
                    </div>
                    <Verse ar={v.ayah_ar} en={v.ayah_en} />
                  </article>
                ))}
              {page && (
                <div className="mt-6 flex items-center justify-between gap-4">
                  <Button
                    onClick={() => setOffset(Math.max(0, offset - PAGE))}
                    disabled={offset === 0}
                    className="group"
                  >
                    <span className="arrow arrow-back">&larr;</span> {t.theme_prev}
                  </Button>
                  <span className="text-ink-faint text-[12.5px]">
                    {t.theme_range(
                      n(offset + 1),
                      n(Math.min(offset + PAGE, page.total)),
                      n(page.total),
                    )}
                  </span>
                  <Button
                    onClick={() => setOffset(offset + PAGE)}
                    disabled={offset + PAGE >= page.total}
                    className="group"
                  >
                    {t.theme_next} <span className="arrow">&rarr;</span>
                  </Button>
                </div>
              )}
            </div>

            <aside className="border-rule bg-panel/50 px-5 py-8 lg:border-s md:px-[30px] md:py-10">
              {theme.subthemes.length > 0 && (
                <>
                  <SectionHead className="mb-4">{t.theme_within}</SectionHead>
                  <button onClick={() => pick(null)} className={subRow(sub === null)}>
                    <span className="flex-1 text-[13.5px]">{t.theme_everything}</span>
                    <Ref en={n(theme.size)} className="text-ink-faint text-[13px]" />
                  </button>
                  {theme.subthemes.map((s) => (
                    <button key={s.id} onClick={() => pick(s.id)} className={subRow(sub === s.id)}>
                      <span className="flex-1 text-[13.5px] leading-tight">
                        {label(lang, s.label, s.label_ar)}
                      </span>
                      <Ref en={n(s.size)} className="text-ink-faint text-[13px]" />
                    </button>
                  ))}
                </>
              )}

              {theme.related.length > 0 && (
                <>
                  <SectionHead className="mt-7 mb-3">{t.theme_nearest}</SectionHead>
                  {theme.related.map((r) => (
                    <Link
                      key={r.id}
                      to={`/themes/${r.id}`}
                      className="border-rule-soft text-ink-soft hover:text-ink block border-b border-dotted py-2.5 text-[13.5px] leading-tight transition-colors duration-[var(--dur-base)]"
                    >
                      {label(lang, r.label, r.label_ar)}
                    </Link>
                  ))}
                  <p className="text-ink-faint mt-3 text-[12px] leading-relaxed">
                    {t.theme_nearestBlurb}
                  </p>
                </>
              )}
            </aside>
          </div>
        </div>
      )}
    </Frame>
  );
}
