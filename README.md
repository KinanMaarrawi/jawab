<div align="center">

# Jawab &nbsp;·&nbsp; جواب

**Read the Quran by meaning, not by wording.**

Ask a question in ordinary English or Arabic and get a short *reading* — three or four passages
chosen to answer it together, in a deliberate order, each with a line on why it belongs.

</div>

![The answer screen: a composed reading above four ranked passages, with a sidebar explaining how they fit together](docs/answer.png)

---

## What this is

Keyword search finds verses that use your words. This finds verses that are *about* what you asked,
which is usually not the same thing — ask about worrying and you want the verse about hardship and
ease, which contains neither word.

Three ways in:

| | |
|---|---|
| **Ask** | A question in plain language. You get a composed reading, not a page of hits. |
| **Trail** | From any verse, the verses closest to it in meaning, each with what it shares. |
| **Themes** | All 6,236 verses grouped into 31 themes and 120 subthemes, browsable by subject. |

Both scripts are always on screen, the interface runs in Arabic or English with full RTL, and the
Arabic is always the larger text — it is the text, the English is a translation of it.

---

## How it works

```
quran_dataset.csv  ──▶  clean  ──▶  embed  ──▶  cluster  ──▶  label  ──▶  serve
  (upstream CSV)          │          │           │            │           │
                     dedupe +    E5-large    UMAP → HDBSCAN  Claude    FastAPI
                     patch 2     6236×1024   → Ward merge    names     + React
                     truncated   vectors     → subdivide     themes
                     verses                                  in 2 languages
```

**Embedding.** Every verse's English translation is embedded with
[`intfloat/multilingual-e5-large`](https://huggingface.co/intfloat/multilingual-e5-large),
L2-normalised, and saved as a 25 MB array. That array *is* the index — there is no vector database.
At 6,236 vectors an exact matrix multiply takes about a millisecond, so an approximate index buys
nothing. Search is ~21 ms end to end, almost all of it encoding the query.

**Clustering** runs in two stages, because one does not work. HDBSCAN on a UMAP projection finds
~161 fine clusters with ~34% noise; Ward agglomerative clustering on the unit-normalised centroids
merges those into 31 broad themes; leftover noise attaches to its nearest theme, so every verse has
exactly one. Themes above 120 verses are then re-clustered internally into subthemes — which is
what surfaced the legal and ritual material (marriage, inheritance, charity, pilgrimage) otherwise
buried inside one 812-verse blob. Verses can belong to more than one theme where the overlap is
real.

**Naming.** Claude reads each group's most representative verses and names it, in English and in
Arabic. Theme names were re-derived from subtheme composition after subdivision, which caught
several that were simply wrong — a theme called "Gardens and Springs of Paradise" turned out to
have cosmic upheaval as its largest subtheme.

**The reading** is composed per question: Claude picks 3–4 of 20 candidates, orders them as a
progression, and writes the synthesis, a line on each passage's job, and notes on near misses.

---

## Two things that turned out to matter

Both were found by measuring rather than by guessing, and both changed the architecture.

### Retrieval was the bottleneck, not composition

A reader's wording rarely resembles scripture, and one query vector is one point in the space — it
cannot reach four passages that each answer a different facet. For *"I can't stop worrying about
the future"*, the passages a reader actually wants rank in the hundreds or thousands:

| probe | 2:155 | 94:5 | 65:3 |
|---|---:|---:|---:|
| `I can't stop worrying about the future` | 170 | 4553 | 280 |
| `fear and loss are part of the test` | **1** | 3639 | 3368 |
| `with hardship comes ease` | 27 | **1** | 533 |
| `trusting God for provision about the future` | 361 | 4900 | **1** |

So the question is first rewritten into 4–5 short probes in the register of the translation, and
their results are unioned. Same question, before and after: confidence 3 → 4, and the answer now
finds 94:5-6 and 65:3 — the passages a person would have picked by hand.

### Similarity scores are too compressed to display

The natural design for a "nearest in meaning" view is distance-from-centre. But raw cosine across a
whole neighbourhood spans about **0.01**:

```
13:28 → 2:153=0.924  4:146=0.919  8:24=0.919  4:152=0.918  9:112=0.916
```

Every neighbour lands on the same ring. So the plot uses rank for radius, and the number shown is
the pair's percentile against the distribution of random verse pairs — which does vary meaningfully
(92.6% to 99.9%) and is a claim that survives scrutiny. Raw cosine is never displayed anywhere.

A related consequence: the nearest-neighbour list is also *curated*. Raw embedding neighbours rank
on shared register as much as shared meaning — 13:28's top five are mostly generic "O believers!"
verses — so 24 are retrieved and Claude keeps the five with a nameable link.

---

## The screens

<table>
<tr><td width="50%">

**Ask** — the entry point, in Arabic

![](docs/ask.png)

</td><td width="50%">

**Themes** — 31 themes sized honestly

![](docs/themes.png)

</td></tr>
<tr><td width="50%">

**Trail** — closest in meaning, with what each shares

![](docs/trail.png)

</td><td width="50%">

**Answer in Arabic**, dark

![](docs/answer-arabic.png)

</td></tr>
</table>

---

## Tech stack

| Part | Tools |
|---|---|
| Index and pipeline | Python, pandas, sentence-transformers (`multilingual-e5-large`), UMAP, HDBSCAN, scikit-learn |
| API | FastAPI, uvicorn, Anthropic SDK (Claude) for the optional composed readings |
| Web | React 18, TypeScript, Vite, Tailwind CSS v4, Arabic and English with full RTL |
| Checks | pytest, axe-core accessibility audit, scripted screenshots |

---

## Running it

```bash
# Python. The dev box is an AMD GPU via ROCm; see requirements.txt for CPU and NVIDIA variants.
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt --extra-index-url https://download.pytorch.org/whl/rocm7.2
cd web && npm install && cd ..

# Optional. Without it everything still works; you lose the composed prose and keep
# the search, the trails and the themes.
echo 'ANTHROPIC_API_KEY=sk-ant-...' > .env

cd api && ../.venv/bin/uvicorn main:app --reload    # :8000
cd web && npm run dev                               # :5173
```

The index and the themes are committed, so it runs immediately. To rebuild them from scratch:

```bash
.venv/bin/python scripts/01_download_data.py       # fetch the upstream CSV
.venv/bin/python scripts/02_clean_data.py          # dedupe, patch, validate → 6,236 rows
.venv/bin/python scripts/03_generate_embeddings.py # → data/embeddings.npy (~70s on GPU, ~5 min CPU)
.venv/bin/python scripts/04_cluster.py             # → data/clusters.json  (--dry-run to tune)
.venv/bin/python scripts/05_label_clusters.py      # Claude names themes and subthemes
.venv/bin/python scripts/06_arabic_labels.py       # and again in Arabic (~$0.20)
```

**Checks.**

```bash
.venv/bin/python -m pytest tests -q                  # 41 tests, ~5s, no model load
.venv/bin/python scripts/audit.py --dist --weight    # axe-core + page weight, production build
.venv/bin/python scripts/shoot.py --lang ar          # screenshot every page, light and dark
```

---

## Layout

```
api/       FastAPI. store.py is the index; compose.py is every Claude call and its guards.
scripts/   The pipeline, numbered in the order you run it, plus audit and screenshot tools.
web/       React 18 + Vite + Tailwind v4. i18n.tsx drives language, direction and number format.
data/      quran_clean.csv, embeddings.npy and clusters.json — the whole index, ~30 MB.
tests/     Data invariants, search logic, the composer's concurrency guards, the rate limiter.
```

---

## Notes on the API

| | |
|---|---|
| `GET /answer?q=&lang=` | The composed reading. Degrades to ranked passages; check `generated`. |
| `GET /ayat/{id}/nearest` | The trail: closest verses, each with what it shares. |
| `GET /search?q=` | Plain semantic search, no composition. |
| `GET /clusters`, `/clusters/{id}`, `/clusters/{id}/ayat` | Themes, subthemes, paginated members. |
| `GET /health` | Model, counts, and this month's composer spend. |

Every Claude call is optional and guarded. Results are cached on disk by normalised input, so a
repeated question is free; concurrent callers for the same question share one call rather than each
paying; and a per-month spend ceiling (`JAWAB_MONTHLY_CAP_USD`, default $5) degrades the app to
plain ranked passages rather than running up a bill. A per-client hourly rate limit
(`JAWAB_RATE_LIMIT_PER_HOUR`, default 40) covers the two endpoints that can spend money.

Roughly **2–3¢ per uncached question**, including the probe rewrite.

---

## Limitations

Worth being straight about.

- **It is a reading aid, not tafsir.** The prompts are constrained to describing what the selected
  passages *do* and why they were chosen. They do not issue rulings, interpret meaning, or resolve
  scholarly disagreement. Nothing here substitutes for scholarship.
- **The themes are statistical, not editorial.** They come from clustering an English translation.
  They are legible and useful, but they are not a scholarly subject index and some verses sit in a
  theme only because that is where the geometry put them.
- **Retrieval is the weakest link.** Probes improved it substantially; it is still the part most
  likely to miss a passage you had in mind.
- **The related-themes edges are nearly meaningless.** Every theme-to-theme centroid similarity is
  around 0.98, so only the *ordering* carries information. A graph view of themes needs a better
  metric first, which is why one isn't here.
- **Search reads the English translation**, so it inherits that translation's word choices. Arabic
  questions work — the model is multilingual and the probes are translated into the register of the
  text — but the matching still happens against English.
- **Short verses are excluded from plain search** (under 8 words), because fragments embed vaguely
  and pollute results. The answer path uses a looser floor so that verses like 94:5 stay reachable.
- **Hosting it is not free.** The backend holds a 2.2 GB model resident, which rules out every free
  serverless tier. It needs a container with ~4 GB of RAM.

---

## Attribution

**Quranic text and translation.** The English is *The Clear Quran* by **Dr. Mustafa Khattab**. The
dataset is [`malekverse/quran-dataset`](https://github.com/malekverse/quran-dataset), CC BY 4.0. Two
upstream defects are corrected in `scripts/02_clean_data.py`: every verse appears twice, and the
translations of 2:217 and 55:27 are truncated at the source.

**Theme names and readings** are generated by **Claude** — the 31 themes and 120 subthemes offline,
and the reading, the per-passage notes and the trail links at the time you ask.

**Typefaces.** Scheherazade New for Quranic Arabic, IBM Plex Sans Arabic for Arabic interface text,
Reem Kufi for labels, Schibsted Grotesk for English.

---

## Status

Working locally: the index and themes are committed, so a clone runs straight away. There is no public deployment, because the backend keeps a 2.2 GB model in memory (see Limitations).

<!-- TODO(Kinan): if you deploy it, add the live link here and in the repo's website field. -->

## Licence

The code is released under the [MIT licence](LICENSE).

The MIT licence does not cover the Quranic text and translation in `data/`. They come from [`malekverse/quran-dataset`](https://github.com/malekverse/quran-dataset) (CC BY 4.0), and the English translation, *The Clear Quran* by Dr. Mustafa Khattab, stays under its own terms.
