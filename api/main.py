"""FastAPI backend: semantic search over Quran ayat + thematic cluster browsing."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from compose import MAX_CANDIDATES, TRAIL_POOL, Composer, to_near_misses
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from ratelimit import rate_limit
from schemas import (
    AnswerPassage,
    AnswerResponse,
    Ayah,
    AyatPage,
    ClusterDetail,
    ClusterListResponse,
    ClusterSummary,
    HealthResponse,
    NearestResponse,
    SearchResponse,
)
from store import MODEL_NAME, Store

ROMAN = ["i", "ii", "iii", "iv", "v", "vi"]

store: Store | None = None
composer: Composer | None = None


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    global store, composer
    store = Store()  # loads the model (~2 GB) once; takes a few seconds
    composer = Composer()
    yield


app = FastAPI(
    title="Quran Semantic Search",
    description="Search the Quran by meaning and explore its themes and subthemes.",
    version="0.2.0",
    lifespan=lifespan,
)
# Deploying the frontend anywhere other than the dev server means its origin must be allowed
# here, or every request fails CORS with no useful error in the UI.
#   JAWAB_ALLOWED_ORIGINS=https://jawab.netlify.app,https://jawab.example.com
DEV_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
ALLOWED_ORIGINS = [
    o.strip() for o in os.environ.get("JAWAB_ALLOWED_ORIGINS", "").split(",") if o.strip()
] or DEV_ORIGINS

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET"],
    allow_headers=["*"],
)


def _store() -> Store:
    assert store is not None, "store not initialised"
    return store


def _composer() -> Composer:
    assert composer is not None, "composer not initialised"
    return composer


def _ayah_or_404(ayah_id: str) -> Ayah:
    found = _store().get_ayat([ayah_id])
    if not found:
        raise HTTPException(status_code=404, detail=f"ayah {ayah_id} not found")
    return found[0]


def _cluster_or_404(cluster_id: int) -> Store:
    s = _store()
    if cluster_id not in s.clusters:
        raise HTTPException(status_code=404, detail=f"cluster {cluster_id} not found")
    return s


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    s = _store()
    return HealthResponse(
        status="ok",
        model=MODEL_NAME,
        ayat_indexed=s.count,
        clusters=len(s.clusters),
        subthemes=len(s.subthemes),
        composer=_composer().available,
        spend=_composer().spend(),
    )


@app.get("/search", response_model=SearchResponse)
def search(
    q: str = Query(min_length=1, max_length=500, description="Natural-language query"),
    limit: int = Query(10, ge=1, le=50),
) -> SearchResponse:
    return SearchResponse(query=q, results=_store().search(q.strip(), limit))


@app.get("/answer", response_model=AnswerResponse, dependencies=[Depends(rate_limit)])
def answer(
    q: str = Query(min_length=1, max_length=500, description="Natural-language question"),
    limit: int = Query(4, ge=1, le=6, description="Passages to fall back to when not composed"),
    lang: str = Query("en", pattern="^(en|ar)$", description="Language to compose the prose in"),
) -> AnswerResponse:
    """Search, then have Claude choose and sequence the passages that answer together.

    Degrades to plain ranked passages when there is no credential, the monthly cap is spent,
    or the call fails — `generated` says which happened and `reason` says why.
    """
    query = q.strip()
    comp = _composer()

    # Retrieval, not composition, is the limiting step: the reader's wording rarely resembles
    # the translation's. Rewrite into probes first, and fall back to the raw query if that fails.
    probes = comp.probes(query)
    candidates = (
        _store().search_probes([query, *probes], MAX_CANDIDATES)
        if probes
        else _store().search(query, MAX_CANDIDATES)
    )
    by_id = {c.id: c for c in candidates}

    composed = comp.reading(query, candidates, lang) if candidates else None
    if composed is None:
        reason = (
            "no candidates"
            if not candidates
            else "no credential"
            if not comp.available
            else "monthly cap reached"
            if comp.spend()["capped"]
            else "composition unavailable"
        )
        return AnswerResponse(
            query=q,
            n_candidates=len(candidates),
            passages=[
                AnswerPassage(roman=ROMAN[i], **c.model_dump())
                for i, c in enumerate(candidates[:limit])
            ],
            generated=False,
            reason=reason,
        )

    # The composer echoes ids back; ignore any it did not get from us.
    chosen = [(p, by_id[p["id"]]) for p in composed["passages"] if p["id"] in by_id]
    return AnswerResponse(
        query=q,
        reading=composed["reading"],
        confidence=composed["confidence"],
        n_candidates=len(candidates),
        passages=[
            AnswerPassage(roman=ROMAN[i], move=p["move"], why=p["why"], **passage.model_dump())
            for i, (p, passage) in enumerate(chosen)
        ],
        near_misses=to_near_misses(composed["near_misses"], by_id),
        generated=True,
    )


@app.get("/ayat/{ayah_id}", response_model=Ayah)
def get_ayah(ayah_id: str) -> Ayah:
    return _ayah_or_404(ayah_id)


@app.get(
    "/ayat/{ayah_id}/nearest",
    response_model=NearestResponse,
    dependencies=[Depends(rate_limit)],
)
def get_nearest(
    ayah_id: str,
    k: int = Query(5, ge=1, le=12),
    links: bool = Query(True, description="Ask Claude what each neighbour shares with the source"),
    lang: str = Query("en", pattern="^(en|ar)$", description="Language to write `shares` in"),
) -> NearestResponse:
    """The verses nearest this one in embedding space.

    Retrieval over-fetches a pool of TRAIL_POOL and, when `links` is on, Claude picks the k
    worth showing. Raw embedding neighbours rank on shared register as much as shared meaning
    ("O believers..." matches "O believers..."), so the unfiltered top-k is noticeably worse.

    `similarity` is raw cosine and is compressed into a narrow band — use `rank` for position
    and `closeness` (percentile against random verse pairs) for anything shown to a reader.
    """
    ayah = _ayah_or_404(ayah_id)
    pool = _store().nearest(ayah_id, TRAIL_POOL if links else k)

    chosen = _composer().trail(ayah, pool, k, lang) if (links and pool) else None
    if chosen is None:
        return NearestResponse(ayah=ayah, neighbors=pool[:k], generated=False)

    by_id = {n.id: n for n in pool}
    neighbors = []
    for link in chosen[:k]:
        n = by_id.get(link["id"])  # ignore anything the composer invented
        if n is None:
            continue
        n.shares = link["shares"]
        neighbors.append(n)

    # The composer picks WHICH neighbours are worth showing; the index still decides their
    # order. Keeping them in link-quality order would make `rank` and `closeness` disagree,
    # and the plot draws its radius from rank while labelling it with closeness.
    neighbors.sort(key=lambda n: -n.similarity)
    for rank, n in enumerate(neighbors, start=1):
        n.rank = rank
    return NearestResponse(ayah=ayah, neighbors=neighbors, generated=True)


@app.get("/clusters", response_model=ClusterListResponse)
def list_clusters() -> ClusterListResponse:
    s = _store()
    return ClusterListResponse(
        n_clusters=len(s.clusters),
        n_subthemes=len(s.subthemes),
        n_noise=s.n_noise,
        n_overlapping_ayat=s.n_overlapping,
        total_ayat=s.count,
        clusters=[ClusterSummary(**s.summary(cid)) for cid in s.clusters],
    )


@app.get("/clusters/{cluster_id}", response_model=ClusterDetail)
def get_cluster(cluster_id: int) -> ClusterDetail:
    s = _cluster_or_404(cluster_id)
    return ClusterDetail(
        **s.summary(cluster_id),
        subthemes=s.subtheme_summaries(cluster_id),
        representative=s.representative(cluster_id),
    )


@app.get("/clusters/{cluster_id}/ayat", response_model=AyatPage)
def get_cluster_ayat(
    cluster_id: int,
    subtheme: str | None = Query(None, description="Restrict to one subtheme, e.g. '0.3'"),
    membership: str = Query(
        "primary",
        pattern="^(primary|also|all)$",
        description="'primary' = this is their main theme; 'also' = secondary members only",
    ),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> AyatPage:
    s = _cluster_or_404(cluster_id)
    if subtheme is not None:
        if subtheme not in s.subthemes:
            raise HTTPException(status_code=404, detail=f"subtheme {subtheme} not found")
        if not subtheme.startswith(f"{cluster_id}."):
            raise HTTPException(
                status_code=400,
                detail=f"subtheme {subtheme} does not belong to cluster {cluster_id}",
            )
    ids = s.member_ids(cluster_id, subtheme, membership)
    return AyatPage(
        cluster_id=cluster_id,
        subtheme_id=subtheme,
        membership=membership,
        total=len(ids),
        offset=offset,
        limit=limit,
        ayat=s.get_ayat(ids[offset : offset + limit]),
    )
