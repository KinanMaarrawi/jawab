import { useEffect } from "react";
import { Route, Routes, useLocation } from "react-router-dom";
import AskPage from "./pages/AskPage";
import AnswerPage from "./pages/AnswerPage";
import TrailPage from "./pages/TrailPage";
import ThemesPage from "./pages/ThemesPage";
import ThemeDetailPage from "./pages/ThemeDetailPage";
import { Frame } from "./components/Chrome";
import { NotFound } from "./components/states";
import { useUI } from "./lib/i18n";

/** A client-side route change does not reset the scroll position; without this you land mid-page. */
function ScrollToTop() {
  const { pathname, search } = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
  }, [pathname, search]);
  return null;
}

export default function App() {
  const { t } = useUI();
  return (
    <>
      <a
        href="#content"
        className="bg-ink text-paper focus:ring-accent sr-only px-4 py-2 text-[14px] focus:not-sr-only focus:absolute focus:start-4 focus:top-4 focus:z-50"
      >
        {t.skip}
      </a>
      <ScrollToTop />
      <div className="px-4 py-6 md:px-12 md:py-11">
        <main id="content" tabIndex={-1} className="mx-auto max-w-[1180px] outline-none">
          <Routes>
            <Route path="/" element={<AskPage />} />
            <Route path="/answer" element={<AnswerPage />} />
            <Route path="/trail/:id" element={<TrailPage />} />
            <Route path="/themes" element={<ThemesPage />} />
            <Route path="/themes/:id" element={<ThemeDetailPage />} />
            <Route
              path="*"
              element={
                <Frame fill>
                  <NotFound />
                </Frame>
              }
            />
          </Routes>
        </main>
      </div>
    </>
  );
}
