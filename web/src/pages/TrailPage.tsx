import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type NearestResponse } from "../lib/api";
import { Frame, Header, SectionHead } from "../components/Chrome";
import { TrailPlot } from "../components/TrailPlot";
import { Loading } from "../components/ui";
import { Failure } from "../components/states";
import { ayahRef, Origin, Ref, Verse } from "../components/Verse";
import { label, useUI } from "../lib/i18n";

export default function TrailPage() {
  const { id = "" } = useParams();
  const { t, lang } = useUI();
  const [data, setData] = useState<NearestResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [active, setActive] = useState<string | null>(null);

  // See AnswerPage: the language is captured when the trail is opened, not tracked afterwards.
  const langAtOpen = useRef(lang);
  langAtOpen.current = lang;

  useEffect(() => {
    let live = true;
    setData(null);
    setError(null);
    setActive(null);
    api
      .nearest(id, langAtOpen.current)
      .then((d) => live && setData(d))
      .catch((e) => live && setError(e));
    return () => {
      live = false;
    };
  }, [id]);

  const a = data?.ayah;

  return (
    <Frame fill={!data}>
      <Header />
      {!!error && <Failure error={error} missing={t.notFound_verse} />}
      {!data && !error && <Loading title={t.trail_loading} />}

      {a && (
        <div className="fade-in">
          <div className="border-rule relative border-b px-5 py-8 md:px-[60px] md:py-12">
            <div className="mb-5 flex flex-wrap items-baseline gap-x-[18px] gap-y-2">
              <h1 className="m-0">
                <Ref {...ayahRef(a)} className="text-[20px] font-medium" />
              </h1>
              <Origin place={a.place_of_revelation} juz={a.juz_no} />
              {a.cluster_label && (
                <Link
                  to={`/themes/${a.cluster_id}`}
                  className="text-accent-quiet text-[13.5px] hover:underline"
                >
                  {label(lang, a.cluster_label, a.cluster_label_ar)}
                  {a.subtheme_label && (
                    <span className="text-ink-faint">
                      {" \u00b7 "}
                      {label(lang, a.subtheme_label, a.subtheme_label_ar)}
                    </span>
                  )}
                </Link>
              )}
            </div>
            <Verse ar={a.ayah_ar} en={a.ayah_en} size="large" />
            <p className="text-ink-soft border-rule-soft mt-5 max-w-[62ch] border-t pt-4 text-[14px] leading-[1.6]">
              {t.trail_blurb}
            </p>
          </div>

          <div className="relative grid lg:grid-cols-[470px_1fr]">
            <div className="border-rule px-5 py-8 lg:border-e md:px-10 md:py-9">
              <div className="lg:sticky lg:top-6">
                <SectionHead className="mb-4">{t.trail_head}</SectionHead>
                <TrailPlot neighbors={data.neighbors} active={active} onSelect={setActive} />
              </div>
            </div>

            <div className="px-5 py-8 md:px-9 md:py-9">
              {data.neighbors.map((v, i) => (
                <article
                  key={v.id}
                  onMouseEnter={() => setActive(v.id)}
                  onMouseLeave={() => setActive(null)}
                  className={`border-rule-soft rise border-b px-3 py-4 transition-colors duration-[var(--dur-base)] ease-[var(--ease)] ${
                    active === v.id ? "bg-accent-wash" : "bg-transparent"
                  }`}
                  style={{ animationDelay: `${60 + i * 50}ms` }}
                >
                  <div className="mb-2 flex flex-wrap items-baseline gap-x-3.5 gap-y-1">
                    <Link to={`/trail/${v.id}`} className="hover:underline">
                      <Ref en={v.reference} ar={v.reference_ar} className="text-[16px] font-medium" />
                    </Link>
                    <Origin place={v.place_of_revelation} juz={v.juz_no} />
                    <Ref en={v.closeness.toFixed(2)} className="text-accent ms-auto text-[14px]" />
                  </div>
                  <Verse ar={v.ayah_ar} en={v.ayah_en} />
                  {v.shares && (
                    <p dir="auto" className="text-accent-quiet m-0 text-[13.5px] leading-[1.5]">
                      <span className="text-ink-faint">{t.trail_common}</span> {v.shares}
                    </p>
                  )}
                </article>
              ))}
              {!data.generated && (
                <p className="text-ink-faint mt-4 text-[12.5px] leading-relaxed">
                  {t.trail_unfiltered}
                </p>
              )}
            </div>
          </div>
        </div>
      )}
    </Frame>
  );
}
