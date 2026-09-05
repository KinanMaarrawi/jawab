# Jawab — جواب

## What This Project Is
A tool for reading the Quran by meaning. You ask a question in ordinary English or Arabic and get
a short **reading**: three or four passages chosen to answer *together*, in a deliberate order, each
with a line on why it belongs. From any verse you can follow a **trail** to its nearest neighbours
in meaning. Every verse is also grouped into 31 themes and 120 subthemes you can browse directly.
Python (FastAPI) backend, React frontend.

The name is جواب, "answer". Wordmark is the Arabic plus a lowercase roman gloss.

## Architecture
```
data/                  → Raw and processed dataset files
scripts/               → One-off data processing scripts (download, embed, cluster)
api/                   → FastAPI backend (search + cluster endpoints)
web/                   → React frontend (Vite + Tailwind)
```

## Tech Stack
- **Embeddings**: `sentence-transformers` with `intfloat/multilingual-e5-large` model
  - This model handles Arabic and English well
  - Prefix queries with "query: " and passages with "passage: " (E5 convention)
- **Vector index**: none. `data/embeddings.npy` (6,236 x 1,024 float32, 25 MB) is loaded into memory
  and searched with an exact matmul, ~1 ms. ChromaDB was removed: it was doing metadata lookup and
  one scalar filter that a dict and a boolean mask do just as well, for 74 MB on disk and a heavy
  dependency. Do not reintroduce a vector DB at this corpus size.
- **Clustering**: UMAP (`umap-learn`, cosine, 5 dims) → `sklearn.cluster.HDBSCAN` (fine clusters) → Ward
  agglomerative merge of centroids (broad themes) → nearest-centroid attachment of noise → per-theme
  subdivision → overlapping secondary membership. The standalone `hdbscan` package is NOT used — it has
  no wheels for Python 3.14, and sklearn's is equivalent.
- **Theme labels**: Claude (`claude-opus-5`, structured output via `client.messages.parse`) reads each cluster's
  15 most representative ayat and returns a name + one-sentence description. `scripts/05_label_clusters.py`;
  needs `ANTHROPIC_API_KEY`. Falls back to c-TF-IDF keyword labels (`label_source: "keywords"`) until run.
- **GPU**: AMD RX 9070 XT (gfx1201) via ROCm. `torch==2.14.0+rocm7.2` from the PyTorch ROCm index. PyTorch
  exposes ROCm as `torch.cuda`, so `torch.cuda.is_available()` is True and sentence-transformers uses it
  automatically. `nvidia-smi` does not exist here; use `rocminfo` / `rocm-smi`. Full embedding run: ~70s on GPU
  vs ~5 min on the 7800X3D.
- **Composer**: `claude-sonnet-5` writes the reading, the probes and the trail links at REQUEST time
  (`api/compose.py`). Optional — see The Answer Pipeline. Not to be confused with
  `scripts/05_label_clusters.py`, which is `claude-opus-5` and runs offline.
- **Backend**: FastAPI with uvicorn
- **Frontend**: React 18 + Vite + Tailwind CSS v4 (`@tailwindcss/vite`), React Router

## Dataset
- **Primary**: `malekverse/quran-dataset` from GitHub
  - CSV with columns: surah_no, surah_name_en, surah_name_ar, surah_name_roman, ayah_no_surah, ayah_no_quran, ayah_ar, ayah_en, juz_no, place_of_revelation, etc.
  - Nominally 6,236 rows (one per ayah), CC BY 4.0. English is Dr. Mustafa Khattab's *The Clear Quran*.
  - Download URL: https://raw.githubusercontent.com/malekverse/quran-dataset/main/quran_dataset.csv
- **Known upstream defects** (handled by `scripts/02_clean_data.py`, never read the raw CSV downstream):
  - The raw CSV has 12,472 rows: every ayah appears twice, identical except `_id`. Dedupe on (surah_no, ayah_no_surah).
  - Two English translations are truncated at the source: 2:217 (just "They") and 55:27. The clean script
    patches them with the full Clear Quran text from quran.com.
  - `_id` is a meaningless Mongo ObjectId and is dropped. `sajdah_no` is null for non-sajdah ayat (expected).
- **Cleaned file**: `data/quran_clean.csv` — 6,236 rows, 19 columns. All later scripts and the API use this.

## Key Design Decisions
- Ayah IDs everywhere (embeddings, clusters.json, API, frontend) are the string `"{surah_no}:{ayah_no_surah}"`, e.g. `"2:255"`
- Embeddings are L2-normalised, so the dot product IS the cosine similarity — no distance conversion anywhere
- `data/embeddings.npy` + `data/embedding_ids.json` are the whole index; verse metadata is read from `data/quran_clean.csv` at startup
- Clustering is two-stage. Stage 1: HDBSCAN (min_cluster_size=10, min_samples=3, eom) on a UMAP-5 projection
  gives ~161 fine clusters with ~34% noise. Stage 2: Ward agglomerative clustering on the unit-normalised
  centroids (distance threshold 0.45) merges them into ~31 broad themes; noise ayat are then attached to the
  nearest theme centroid so every ayah has exactly one theme. `n_core` per cluster counts HDBSCAN-placed ayat.
- Things that were tried and do NOT work: PCA before HDBSCAN (80% noise or one blob); raising min_cluster_size
  to 40-80 directly (eom collapses to 2 clusters, leaf leaves 50-65% noise); average/complete-linkage merging
  with a cosine cut-off (E5 centroid similarities are compressed into ~0.85-0.97, so any single cut-off either
  merges nothing or chains everything into one 3000+ ayah cluster). Ward avoids the chaining.
- `scripts/04_cluster.py --dry-run` prints stats; UMAP output is cached in `data/cache/` so sweeps are fast.
- **Themes are not a partition.** Every ayah has exactly one PRIMARY theme (coverage guarantee), and may
  additionally belong to up to `--max-secondary` (3) others. An ayah joins a subtheme as a secondary member
  if it resembles that subtheme's centroid more than `--overlap-percentile` (60) of its own members do.
  A per-subtheme bar is required because absolute cosine margins are useless here: the median gap between
  an ayah's best and second-best theme is ~0.008. Currently 1,268 ayat (20%) have a secondary theme.
- **Subthemes**: themes with >= `--min-subdivide` (120) ayat are re-clustered internally (UMAP + HDBSCAN,
  min_cluster_size 15, noise attached to the nearest subtheme). 21 of 31 themes split into 120 subthemes.
  This is what surfaced the legal/ritual material (marriage, pilgrimage, charity, prayer, inheritance) that
  was otherwise buried in one 812-ayah cluster. Subtheme ids are strings, `"{theme}.{n}"`, e.g. `"0.3"`.
- `related` on each theme holds the top-5 nearest other themes by centroid cosine. Intended as the substrate
  for a future graph view. NOTE: absolute values are all ~0.98 (E5 compression) — only the ranking is meaningful.
- Re-running `04_cluster.py` carries over existing Claude labels by member-overlap (Jaccard >= 0.7), so
  re-clustering does not throw away paid-for labels. Only genuinely new groups need labelling.
- Keyword labels (c-TF-IDF, BERTopic style, Quran-specific stop words removed) are placeholders only; real labels come
  from Claude via `scripts/05_label_clusters.py`. Representative ayat = 15 closest to the centroid (the API
  returns the top 5 in `/clusters/{id}` and the top 1 as `sample` in `/clusters`).
- Subthemes are labelled one PARENT THEME PER CALL, not one per subtheme: Claude sees all siblings together and
  picks names that distinguish them. 21 calls instead of 120, and better names.
- Theme names were RE-DERIVED from subtheme composition after subdivision (14 of 31 renamed). The original names
  came from 15 representative verses each, before subthemes existed, and several were provably wrong: the theme
  called "Gardens and Springs of Paradise" had cosmic upheaval as its largest subtheme. Subtheme composition is
  much stronger evidence than a verse sample - re-derive parent names whenever subdivision changes.
- All 31 themes and all 120 subthemes currently carry Claude labels + descriptions. `tests/test_clustering_data.py`
  asserts labels are non-empty, unique within a parent, and that any `label_source: "claude"` entry has a description.
  Keyword labels ("Bones - Reduced - Really") are a fallback for NEW groups only and must never ship to the UI.
- `data/clusters.json` is the single clustering artifact; the API loads it at startup and joins cluster ids onto search results.
  Nothing else is mutated after embedding, so re-clustering never requires re-embedding.
- Frontend calls `/api/*`, which Vite proxies to `http://localhost:8000` (path prefix stripped). Tailwind v4 via `@tailwindcss/vite`.
- Embed the **English translation** for semantic search (multilingual model understands English better for query matching)
- Keep **both Arabic and English** in the in-memory verse table so results can show both
- Use E5 model's prefix convention: all passages prefixed "passage: " at embed time, all queries prefixed "query: " at search time
- HDBSCAN over KMeans because Quranic themes don't split into equal-sized buckets — some themes have 3 ayat, some have 300
- Cluster labels are generated by Claude from each cluster's 15 most representative ayat (see scripts/05)

## The Answer Pipeline (api/compose.py)
Three Claude calls back the app, all optional. With no credential, past the monthly cap, or on any
error, every endpoint degrades to plain ranked results — `generated: false` and `reason` say which.

1. **Probes** — the question is rewritten into 4-5 short statements in the register of the
   translation, then all of them are embedded and their results unioned (`search_probes`).
   **This is the single biggest quality lever in the project.** Retrieval, not composition, is the
   bottleneck: for "I can't stop worrying about the future" the raw query ranks 2:155 at 170,
   94:5 at 4553 and 65:3 at 280 — none reachable. Probes put each at rank 1. One query vector is
   one point in the space and cannot reach several passages that each answer a different facet.
2. **Reading** — Claude picks 3-4 of the 20 candidates, ORDERS them as a progression, and writes
   the synthesis, a `move` and `why` per passage, `near_misses`, and a 0-5 confidence.
3. **Trail** — for a verse, 24 neighbours are retrieved and Claude picks the 5 with a nameable
   link. Raw embedding neighbours rank on shared *register* as much as shared meaning (13:28's
   top-5 are mostly generic "O believers!" verses), so the unfiltered list is markedly worse.

Notes that matter:
- `anthropic.Anthropic()` constructs fine with NO credential and raises a bare `TypeError` — not an
  `AnthropicError` — only when building request headers. `Composer.available` therefore checks
  `client.api_key or client.auth_token`; every call site catches `(AnthropicError, TypeError)`.
- The key is read from `.env` at the project root via `python-dotenv`. `.env` is gitignored.
- Guards: a disk cache under `data/cache/compose/` keyed on the normalised input plus
  `PROMPT_VERSION` (bump it to invalidate), and a per-calendar-month spend ledger at
  `data/cache/spend.json`. Past `JAWAB_MONTHLY_CAP_USD` (default 5) no further calls are made.
- Roughly 2-3¢ per uncached question including probes; repeats are free.
- **The composer's shared state is touched from a threadpool** — FastAPI runs these sync endpoints
  there, so concurrency is real, not theoretical. Two sites are guarded and must stay guarded:
  - `_charge` holds `_ledger_lock`. The ledger is read-modify-write; without the lock concurrent
    charges all read the same starting figure and the last writer wins. Measured before the fix:
    **1 call recorded out of 50**, which means the spend cap silently never trips.
  - `_memoize` coalesces concurrent callers for one key behind a single `threading.Event`, so only
    one of them pays. React StrictMode's double-effect alone doubled the cost of every question in
    development; two browser tabs do the same in production.
  `tests/test_concurrency.py` covers both, plus a failed production not wedging a key forever.
- **Register is constrained on purpose.** The prompts forbid rulings, pastoral advice, "Islam says",
  and any claim not visible in the supplied text. A `why` explains why a passage was SELECTED, not
  what it means. This is deliberate — do not loosen it.
- **The reading must be PLAIN.** The first version wrote things like "Trust in God is grounded first
  in who He is—the Ever-Living who never dies—then in what that trust secures: sufficiency in the
  face of hardship, provision beyond calculation, and a Will that always reaches its end." That was
  rejected as "just words". The prompt now carries a worked good/bad example and bans stacked
  dash-and-colon clauses, verbs turned into nouns (sufficiency, provision, reliance, recompense),
  and sentences over 20 words. 35-55 words, three or four short sentences. If you touch
  SYSTEM_READING, keep the examples — they do most of the work.
- `ANSWER_MIN_WORDS` (5) is looser than search's `MIN_WORDS` (8): the composer rejects junk itself,
  so the answer path trades precision for recall. At 8, 94:5 ("So, surely with hardship comes ease",
  six words) is unreachable — the most famous hardship/ease verse in the book.

## API Shape
- `/answer` — the composed reading. Falls back to ranked passages; check `generated`.
- `/ayat/{id}` — one verse. `/ayat/{id}/nearest?k=5&links=true` — the trail.
  `similarity` is raw cosine and is COMPRESSED (a whole neighbourhood spans ~0.01) — never show it
  and never plot it. Use `rank` for position and `closeness` (percentile against random verse pairs,
  computed in `Store.closeness` from a 2000-verse sample built at startup) for anything a reader sees.
  Claude selects WHICH neighbours; the index still orders them, so rank and closeness agree.
- `/clusters` — theme list with `n_subthemes`, `n_also`, `related`, and a `sample` ayah each.
- `/clusters/{id}` — theme + subtheme summaries + top 5 representative ayat. Does NOT include the member list.
- `/clusters/{id}/ayat` — the members, PAGINATED (`offset`, `limit<=200`), filterable by `subtheme` and by
  `membership` (`primary` | `also` | `all`). The unpaginated version was a 699 KB response for theme 0.
- Every ayah carries `cluster_id`/`cluster_label`, `subtheme_id`/`subtheme_label`, and `also[]`.

## Search Behaviour (api/store.py)
- Ayat whose English translation is under 8 words (637 of them) are excluded from `/search` by a
  boolean mask on `Store.n_words`. They remain in the index and in the cluster explorer, and
  `/answer` uses a looser floor. Fragments like "They" or "Most Merciful," embed vaguely and were
  polluting results.
- There is NO query expansion. A "verses about " prefix on short queries was removed: it was never
  validated and measurement showed it hurt — on "I can't stop worrying about the future" it pushed
  2:155 from rank 170 down to 1049. Reaching several facets of a question is `search_probes`' job.
- Search over-fetches 4x `limit`, then collapses consecutive ayat from the same surah into one passage result
  (`SearchResult` is a passage: `ayah_ids`, `ayah_no_start`/`_end`, joined text, score = best member). Only
  passages count toward `limit`.

## Interface Language & RTL (web/src/lib/i18n.tsx)
The language toggle is NOT a display preference. `LangProvider` sets `<html lang dir>`, switches
every string, writes numbers in Arabic-Indic digits, and is passed to the API so the composed prose
comes back in that language. It does NOT change which script leads a verse — the Arabic always
does. Arabic is the DEFAULT interface language: the text is Arabic, and an English-only chrome
around it was the first thing called out as wrong.

- Layout uses LOGICAL properties everywhere (`ps-`/`pe-`, `ms-`/`me-`, `border-s`/`border-e`,
  `text-start`/`text-end`). A physical `left`/`right` in a component is a bug. Arrows use `.arrow`.
- **Any English string inside the RTL document needs `dir`.** Without it the trailing full stop of an
  English sentence jumps to the far side of the line. Generated prose uses `dir="auto"` (direction
  from the first strong character); the English translation of a verse is explicitly `dir="ltr"`.
- References run left to right in both scripts, so `<Ref>` isolates them with `dir="ltr"` — but it
  shows the ARABIC surah name and Arabic-Indic digits in Arabic (`store.arabic_ref`, `reference_ar`).
- Theme and subtheme names have Arabic equivalents in `clusters.json` (`label_ar`,
  `description_ar`), generated by `scripts/06_arabic_labels.py`. `i18n.label()` picks and falls back
  to English, so a newly-clustered group with no Arabic name still renders.
- The Arabic is NOT a translation of the English table. Several strings were restructured because a
  literal rendering was wrong: `{n} subthemes` has no single Arabic noun form that agrees across
  2-18, so it became `المواضيع الفرعية: {n}`; `اعتباطًا` was the wrong sense for "at random". If you
  add a string, get the Arabic reviewed rather than translating it yourself — this was a specific
  correction from Kinan, who is a native speaker.
- Probes stay ENGLISH whatever the interface language, because they are matched against the English
  translation. Only the composed prose follows the language.
- **The language is captured when a question is asked, not tracked.** `langAtAsk` / `langAtOpen` are
  refs, deliberately NOT effect dependencies: switching language with an answer already on screen
  would re-run probes + reading — another ten seconds and another paid call — to restate something
  the reader can already see. The prose therefore stays in the language it was written in until the
  next question. That is a deliberate trade, not an oversight.
- The sidebar carries no colophon. Attribution for the translation and for Claude belongs in the
  README, not on every screen.

## Design System (web/src/index.css)
Built from a Claude Design mockup (`Jawab.dc.html`); an earlier manuscript/mosaic direction was
rejected wholesale. Do not reintroduce it — no zellij band, no Literata/Amiri/Plex Mono, no
ochre-and-lapis palette.

- **Thesis: a bordered plate on a ground.** Every screen is one `.frame` — a hairline border and a
  hard 2px offset instead of a soft shadow. NO border radius anywhere, no card feeds, no floating
  panels. The design is drawn with rules.
- **Two palettes, both designed**, not one inverted: **parchment** (light) and **lacquer** (dark),
  toggled by a half-disc icon button in the header. Tokens are CSS variables on
  `:root[data-theme=...]`, exposed to Tailwind via `@theme inline`. Never hardcode a hex in a
  component. `--accent` is the only saturated colour; `--meccan`/`--medinan` encode revelation place.
- **Type**: Reem Kufi is the LABELLING voice (references, theme names, counts, plot labels);
  Scheherazade New is the Quranic Arabic; Schibsted Grotesk is the UI and the reading English.
  `.sh` is the section header — 10.5px, letterspaced, uppercase, never a large bold heading.
- **The Arabic is always the larger text, in both interface languages.** It is the text; the English
  is a translation of it. Switching the interface to English changes the chrome around a verse, not
  which script is the subject. Both are always visible; neither is behind a hover or a toggle.
- **Ornament** is one twelve-pointed star (`.star` clip-path) at three sizes — wordmark, field
  marker, plot centre — plus a masked 32-spoke `Rosette` on the entry screen and the `.hatch`
  lattice. That is the whole vocabulary; resist adding to it. The mockup's four-colour foot stripe
  was REMOVED: it meant nothing to a reader, and the frame's own border closes the plate.
- **Every control comes from `components/ui.tsx`** — `Button`/`ButtonLink` (primary, secondary,
  quiet), `Segmented`, `Loading`, `Skeleton`, `ErrorNote`. Add a variant rather than a bespoke
  className; a drift of one-off controls was the main complaint about the first pass.
- **Nothing on screen may be unexplained.** Every section heading that is not self-evident carries a
  one-line `SectionIntro`. The entry screen's "6,236 verses · 31 themes" row was cut as decoration.
  If you add an element, it states something true or it does not ship.
- **Motion is snappy, not smooth.** `--ease` is expo-out (`cubic-bezier(.16,1,.3,1)`): most of the
  distance is covered in the first third, then it settles. `--ease-back` overshoots slightly and is
  for anything that pops — presses, plot nodes, arrows. Durations are short (110/190/360ms) and
  list staggers are tight. Everything clickable has `active:scale`, so the control moves under the
  pointer instead of waiting for the page. Do not swap these for linear or generic ease-in-out;
  the reactive feel is the point.
- Staggered `.rise` for lists, `.fade-in` for arriving content, `.shimmer` for skeletons, `.sweep`
  for the loading rule. That rule is deliberately NOT a progress bar: the wait is one request of
  unknown length and a filling percentage would be inventing information.
  `prefers-reduced-motion` is honoured globally.
- **`transform` is physical; layout is logical.** `.sweep` needs a separate `sweep-rtl` keyframe
  because the bar's resting position is the inline start — the left edge in English, the right in
  Arabic — so one set of keyframes made it start a third of the way across and fly off screen under
  RTL. Same trap for arrows: `.arrow` mirrors with `scaleX(-1)`, and the hover nudge has to compose
  with that flip rather than replace it. Any new `translateX` animation must be checked in Arabic.
- The entry screen is the field and the examples, nothing else: no explanatory paragraph, and the
  submit control is the arrow alone with the label on `aria-label`/`title`.
- **`@layer base` is mandatory** for element selectors. Unlayered CSS beats every layered Tailwind
  utility regardless of specificity, so a bare `a { color: inherit }` silently killed `text-*` on
  every link. If a colour utility mysteriously does nothing, check this first.
- Numbers shown to readers are calibrated, never raw: passage bars in the answer sidebar stretch the
  observed range across the track (absolute scores span ~0.02 and render as four identical blocks),
  and trail figures are percentiles. Similarity scores are never displayed.

## Deploying
Two halves with very different needs; see the README for the full plan.
- **Frontend** is static and fits any free host. `VITE_API_BASE` overrides the API origin at BUILD
  time (`import.meta.env`, typed in `src/vite-env.d.ts`); it defaults to the relative `/api`, so a
  host that rewrites `/api/*` to the backend needs no configuration at all.
- **Backend** loads a 2.24 GB model, so it does NOT fit a serverless function (Netlify and Vercel
  cap at ~1 GB memory and 250 MB unzipped). It needs a container with ~4 GB of RAM.
- `JAWAB_ALLOWED_ORIGINS` is a comma-separated CORS allow-list, defaulting to the dev server. A
  deployed frontend on any other origin fails CORS with nothing useful shown in the UI.
- `JAWAB_RATE_LIMIT_PER_HOUR` (default 40, `0` disables) limits `/answer` and `/ayat/{id}/nearest`
  per client — the two endpoints that can spend money. In-memory and per-process, so a
  multi-instance deployment needs a shared store. `X-Forwarded-For`'s first hop identifies the
  caller behind a proxy; it is client-controlled, so this is a courtesy limit, not a security
  boundary.
- `JAWAB_MONTHLY_CAP_USD` is the spend ceiling. A public `/answer` spends the deployer's key, so
  the cap is the only thing standing between an open endpoint and a real bill — it is a safety
  control, not a convenience. There is no per-IP rate limiting yet.

## Auditing
```bash
.venv/bin/python scripts/audit.py --dist --weight   # axe-core + transferred bytes, production build
```
Runs axe-core over every page in both languages and both schemes and exits non-zero on any
serious, critical or moderate violation, so it can gate a commit. `--dist` audits the built bundle
on :4173 (`npm run preview`) rather than the dev server — measure weight there, since the dev
server ships unbundled modules and reports about 2 MB a page against a real 144-345 KB.

Accessibility decisions that are load-bearing: one `<h1>` per page (visually hidden on Ask and
Themes, where the design has no visible title), a skip link to `<main id="content">`, `aria-live`
on the answer while it composes, `aria-pressed` on the segmented controls, and `role="img"` plus a
text list beside the trail plot so the graph is never the only carrier of information.

## Reviewing the UI
There is no browser extension in this environment; screenshot the running app instead:
```bash
.venv/bin/python scripts/shoot.py --tag now --lang ar --width 1440       # all pages, light + dark
.venv/bin/python scripts/shoot.py --lang en --only ask,answer,themes     # the other direction
.venv/bin/python scripts/shoot.py --width 420 --only ask,answer-ar --full   # phone
```
It reports console/page errors per theme. Requires Vite on :5173 and the API on :8000. Read the
PNGs to review them. Full-page shots do NOT show sticky positioning — use viewport shots for that.
ALWAYS review Arabic as well as English: the bidi and mirroring bugs are invisible in English.
When a style looks wrong, check the computed style with Playwright before editing; twice now the
screenshot and the live DOM disagreed.

## Conventions
- Python 3.11+, use type hints everywhere
- Format with ruff (line length 100)
- Use pydantic models for API request/response schemas
- Frontend components in `web/src/components/`, pages in `web/src/pages/`
- API base URL is `http://localhost:8000` in dev
- Arabic renders with `dir="rtl"`: Scheherazade New for Quranic text, IBM Plex Sans Arabic for
  interface copy, Reem Kufi for labels. Amiri is no longer used.

## How to Run (Dev)
```bash
# One-time: Python env (ROCm torch for the AMD GPU; see requirements.txt for CPU/NVIDIA variants)
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt --extra-index-url https://download.pytorch.org/whl/rocm7.2
cd web && npm install && cd ..

# Optional: the composed reading, trail links and probes. Without this the app still runs,
# it just falls back to plain ranked passages.
echo 'ANTHROPIC_API_KEY=sk-ant-...' > .env      # gitignored; loaded by api/compose.py

# Backend (from api/ so `schemas`/`store` imports resolve)
cd api && ../.venv/bin/uvicorn main:app --reload

# Frontend
cd web && npm run dev      # http://localhost:5173
```

## Scripts (run in order for first-time setup)
```bash
python scripts/01_download_data.py        # Fetch raw CSV from GitHub → data/quran_dataset.csv
python scripts/02_clean_data.py           # Dedupe + patch + validate → data/quran_clean.csv
python scripts/03_generate_embeddings.py  # Embed all ayat → data/embeddings.npy (~70s on GPU)
python scripts/04_cluster.py              # UMAP → HDBSCAN → Ward merge → data/clusters.json (--dry-run to tune)
ANTHROPIC_API_KEY=... python scripts/05_label_clusters.py  # Claude names themes + subthemes (writes back in place)
python scripts/06_arabic_labels.py       # Arabic names for the same, for the Arabic UI (~$0.20)
python -m pytest tests -q                 # data invariants + search logic (no model load, ~4s)
```

## Common Pitfalls
- `vite preview` binds IPv6 loopback only, so `localhost:4173` is refused while `127.0.0.1:4173` works
- `pkill -f "<pattern>"` matches the agent's own shell command and kills it (exit 144). Kill by
  listening PID instead — this has now happened three times
- The E5 model is ~2.3GB on first download — it caches after that
- HDBSCAN's min_cluster_size matters a lot: start with 10, tune from there (`scripts/04_cluster.py --dry-run` prints stats)
- Dev box is Python 3.14 + AMD GPU (ROCm); the standalone `hdbscan` package does not build there
- The ROCm torch wheel is multi-GB: `pip install` with `TMPDIR` on `/tmp` (16 GB tmpfs) can hit "Disk quota
  exceeded" — set `TMPDIR` to a directory on /home if that happens
- Arabic text in JSON responses needs `ensure_ascii=False` in serialization
- Stopping the dev servers: kill by LISTENING PID (`ss -tlnp | grep -oP ':8000.*pid=\K[0-9]+'`), then
  confirm the port is free. `pkill -f "uvicorn main:app"` matches the agent's own shell and aborts it;
  `pgrep -f "bin/uvicorn"` misses the process because it runs as `python3`. A stale server silently
  serves old data. After restarting, assert on a field you just changed before trusting a response.
- A `curl` retry loop with no delay burns all its attempts in under a second against a refused
  connection — use `curl --retry N --retry-delay S --retry-connrefused` when waiting for startup.
- React dev server proxies to FastAPI — configure vite.config.ts proxy

## Out of Scope (for now)
- User accounts or saving searches
- Audio/recitation features
- Multiple translation comparison
- Tafsir integration (planned for v2 — data available at islamAndAi/QURAN-NLP)
