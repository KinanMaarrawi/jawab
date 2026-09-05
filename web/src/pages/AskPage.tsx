import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Frame, Header, SectionHead } from "../components/Chrome";
import { Rosette, Star } from "../components/Marks";
import { Button } from "../components/ui";
import { useUI } from "../lib/i18n";

export default function AskPage() {
  const { t, dir } = useUI();
  const [q, setQ] = useState("");
  const navigate = useNavigate();

  const ask = (text: string) => {
    const trimmed = text.trim();
    if (trimmed) navigate(`/answer?q=${encodeURIComponent(trimmed)}`);
  };

  return (
    <Frame fill>
      <Rosette
        style={
          dir === "rtl" ? { left: -390, top: -300 } : { right: -390, top: -300 }
        }
      />
      <Header />

      <div className="relative flex flex-1 flex-col justify-center px-6 py-14 md:px-[60px]">
        <div className="fade-in max-w-[770px]">
          <h1 className="sr-only">{t.page_ask}</h1>
          <SectionHead className="mb-5" id="ask-head">
            {t.ask_head}
          </SectionHead>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              ask(q);
            }}
            className="border-ink flex items-center gap-4 border-b-[1.5px] pb-4"
          >
            <Star size={11} className="text-accent" />
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              autoFocus
              dir="auto"
              placeholder={t.ask_placeholder}
              aria-label={t.ask_label}
              aria-describedby="ask-head"
              enterKeyHint="search"
              className="text-ink-strong placeholder:text-ink-faint/55 min-w-0 flex-1 bg-transparent text-[24px] leading-[1.24] tracking-[-0.015em] outline-none md:text-[35px]"
            />
            <Button
              type="submit"
              variant="quiet"
              disabled={!q.trim()}
              aria-label={t.ask_submit}
              title={t.ask_submit}
              className="group text-[22px] leading-none"
            >
              <span className="arrow">&rarr;</span>
            </Button>
          </form>
        </div>

        <div className="flex max-w-[820px] flex-wrap gap-2.5 pt-8 md:pt-10">
          {t.ask_examples.map((ex, i) => (
            <button
              key={ex}
              onClick={() => ask(ex)}
              dir="auto"
              className="rise border-rule-soft text-ink-soft hover:border-ink hover:text-ink hover:bg-accent-wash bg-paper/50 border px-4 py-2 text-start text-[14.5px] transition-[color,border-color,background-color,transform] duration-[var(--dur-base)] ease-[var(--ease-back)] hover:-translate-y-0.5 active:translate-y-0 active:scale-[0.98]"
              style={{ animationDelay: `${90 + i * 45}ms` }}
            >
              {ex}
            </button>
          ))}
        </div>
      </div>
    </Frame>
  );
}
