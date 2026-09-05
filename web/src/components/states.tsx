/**
 * What the app shows when there is nothing to show. These are real pages, not error strings:
 * a wrong URL or a deleted verse should still look like the product and offer a way onward.
 */
import { Link } from "react-router-dom";
import { ApiError } from "../lib/api";
import { useUI } from "../lib/i18n";
import { Star } from "./Marks";
import { ButtonLink } from "./ui";

export function NotFound({ message }: { message?: string }) {
  const { t } = useUI();
  return (
    <div className="fade-in flex flex-1 flex-col justify-center px-6 py-20 md:px-[60px]">
      <Star size={22} className="text-accent mb-6" />
      <h1 className="kufi text-ink m-0 text-[28px] font-medium md:text-[34px]">
        {t.notFound_title}
      </h1>
      <p className="text-ink-soft mt-3 max-w-[46ch] text-[16px] leading-[1.6]">
        {message ?? t.notFound_page}
      </p>
      <div className="mt-8 flex flex-wrap gap-3">
        <ButtonLink to="/" variant="primary">
          {t.notFound_home}
        </ButtonLink>
        <ButtonLink to="/themes">{t.notFound_themes}</ButtonLink>
      </div>
    </div>
  );
}

/**
 * Renders the right thing for a failure: a not-found page when the thing does not exist, a
 * plain explanation when the index is unreachable or the caller has asked too much, and the
 * raw detail only as a last resort.
 */
export function Failure({ error, missing }: { error: unknown; missing: string }) {
  const { t } = useUI();
  if (error instanceof ApiError) {
    if (error.notFound) return <NotFound message={missing} />;
    if (error.rateLimited)
      return <Message title={t.error} body={t.error_rateLimited} />;
    if (error.status === 0) return <Message title={t.error} body={t.error_offline} />;
  }
  return <Message title={t.error} body={String((error as Error)?.message ?? error)} />;
}

function Message({ title, body }: { title: string; body: string }) {
  const { t } = useUI();
  return (
    <div className="fade-in px-6 py-16 md:px-[60px] md:py-20" role="alert">
      <h1 className="kufi text-ink m-0 text-[22px] font-medium">{title}</h1>
      <p className="text-ink-soft mt-2 max-w-[52ch] text-[15px] leading-[1.6]">{body}</p>
      <Link
        to="/"
        className="text-accent hover:text-accent-deep group mt-5 inline-flex items-center gap-1.5 text-[14px] hover:underline"
      >
        <span className="arrow arrow-back">&larr;</span> {t.notFound_home}
      </Link>
    </div>
  );
}
