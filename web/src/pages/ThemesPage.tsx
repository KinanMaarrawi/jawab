import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type ClusterListResponse } from "../lib/api";
import { Frame, Header } from "../components/Chrome";
import { Loading, Skeleton } from "../components/ui";
import { Failure } from "../components/states";
import { label, useUI } from "../lib/i18n";

function ThemesSkeleton() {
  return (
    <div className="fade-in relative grid gap-x-[60px] px-5 py-8 md:grid-cols-2 md:px-[60px] md:py-11">
      {Array.from({ length: 12 }, (_, i) => (
        <div key={i} className="border-rule-soft grid grid-cols-[1fr_74px] gap-3.5 border-b py-3.5">
          <div>
            <Skeleton className="h-4" style={{ width: `${45 + ((i * 13) % 45)}%` }} />
            <Skeleton className="mt-2.5 h-[3px] w-full" />
          </div>
          <Skeleton className="ms-auto h-3 w-10" />
        </div>
      ))}
    </div>
  );
}

export default function ThemesPage() {
  const { t, n, lang } = useUI();
  const [data, setData] = useState<ClusterListResponse | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    api
      .clusters()
      .then(setData)
      .catch(setError);
  }, []);

  const largest = data ? Math.max(...data.clusters.map((c) => c.size)) : 1;
  const sorted = data ? [...data.clusters].sort((a, b) => b.size - a.size) : [];

  return (
    <Frame fill={!data}>
      <Header />
      <h1 className="sr-only">{t.page_themes}</h1>
      {!!error && <Failure error={error} missing={t.notFound_page} />}
      {!data && !error && (
        <>
          <Loading title={t.themes_loading} />
          <ThemesSkeleton />
        </>
      )}

      {data && (
        <div className="relative grid gap-x-[60px] px-5 py-8 md:grid-cols-2 md:px-[60px] md:py-11 md:pb-13">
          {sorted.map((c, i) => (
            <Link
              key={c.id}
              to={`/themes/${c.id}`}
              className="border-rule-soft rise group grid grid-cols-[1fr_74px] items-baseline gap-3.5 border-b py-3.5 transition-transform duration-[var(--dur-fast)] ease-[var(--ease-back)] hover:translate-x-0.5 active:scale-[0.995] rtl:hover:-translate-x-0.5"
              style={{ animationDelay: `${Math.min(i, 16) * 22}ms` }}
            >
              <div className="min-w-0">
                <span className="kufi text-[16.5px] leading-tight group-hover:underline">
                  {label(lang, c.label, c.label_ar)}
                </span>
                {c.n_subthemes > 0 && (
                  <span className="text-ink-faint ms-2 text-[12.5px]">
                    {t.themes_subthemes(n(c.n_subthemes))}
                  </span>
                )}
                <div className="bg-rule-soft mt-2 h-[3px]" aria-hidden>
                  <div
                    className="bg-accent h-[3px] transition-[width] duration-[var(--dur-slow)] ease-[var(--ease)] group-hover:opacity-80"
                    style={{ width: `${Math.round((c.size / largest) * 100)}%` }}
                  />
                </div>
              </div>
              <div className="text-ink-soft text-end text-[13px]">
                {n(c.size)}
                <div className="text-ink-faint mt-[3px] text-[11.5px]">
                  {t.themes_meccan(n(Math.round(c.meccan_share * 100)))}
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </Frame>
  );
}
