"""Loads the embedding model, the verse table, the vectors and the clusters once at startup.

There is no vector database. The corpus is 6,236 vectors of 1,024 float32 — 25 MB — so an exact
matmul against all of them takes about a millisecond and is both simpler and more accurate than
an approximate index. Chroma was doing metadata lookup and a scalar filter that a dict and a
boolean mask do just as well, for 74 MB on disk and a heavy dependency.
"""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from schemas import (
    Ayah,
    Neighbor,
    RelatedTheme,
    SearchResult,
    SubthemeSummary,
    ThemeRef,
    VerseSegment,
)
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CLEAN_PATH = DATA_DIR / "quran_clean.csv"
CLUSTERS_PATH = DATA_DIR / "clusters.json"
EMBEDDINGS_PATH = DATA_DIR / "embeddings.npy"
EMBEDDING_IDS_PATH = DATA_DIR / "embedding_ids.json"

MODEL_NAME = "intfloat/multilingual-e5-large"

# Everything a result needs to render, so nothing has to be joined back to the CSV per request.
META_COLUMNS = [
    "surah_no",
    "surah_name_en",
    "surah_name_ar",
    "surah_name_roman",
    "ayah_no_surah",
    "ayah_no_quran",
    "ayah_ar",
    "ayah_en",
    "juz_no",
    "place_of_revelation",
]

MIN_WORDS = 8  # translations shorter than this embed vaguely and are excluded from search
ANSWER_MIN_WORDS = 5  # the composer rejects junk itself, so /answer trades precision for
# recall: at 8, "So, surely with hardship comes ease" (94:5, six words) is unreachable.
CANDIDATE_MULTIPLIER = 4  # over-fetch so passage grouping still fills `limit`

# Raw E5 cosine similarities are compressed into a narrow band (the top-5 neighbours of a
# verse typically span 0.01), so they are useless as a displayed number or a plot radius.
# We calibrate each pair against the distribution of similarities between random verse pairs;
# that percentile does vary meaningfully (92-99.9) and is what the UI shows.
CALIBRATION_SAMPLE = 2000  # verses; yields ~2M pairs, ~0.5s at startup
CALIBRATION_SEED = 0

EMPTY = {
    "clusters": [],
    "assignments": {},
    "n_noise": 0,
    "n_subthemes": 0,
    "n_overlapping_ayat": 0,
}


ARABIC_INDIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def arabic_ref(surah_name_ar: str, surah_no: int, ayah_range: str) -> str:
    """ "البقرة ٢:١٥٢" — a reference an Arabic reader would actually write."""
    return f"{surah_name_ar} {surah_no}:{ayah_range}".translate(ARABIC_INDIC)


def _sort_key(ayah_id: str) -> tuple[int, int]:
    surah, ayah = ayah_id.split(":")
    return int(surah), int(ayah)


Hit = tuple[str, dict[str, Any], float]


def group_consecutive(hits: list[Hit]) -> list[list[Hit]]:
    """Split hits into runs of consecutive ayat within a single surah.

    Sorts by (surah, ayah) and starts a new run wherever the surah changes or the ayah
    number does not increase by exactly 1.
    """
    runs: list[list[Hit]] = []
    for hit in sorted(hits, key=lambda h: (h[1]["surah_no"], h[1]["ayah_no_surah"])):
        prev = runs[-1][-1][1] if runs else None
        if (
            prev is not None
            and prev["surah_no"] == hit[1]["surah_no"]
            and prev["ayah_no_surah"] + 1 == hit[1]["ayah_no_surah"]
        ):
            runs[-1].append(hit)
        else:
            runs.append([hit])
    return runs


class Store:
    def __init__(self) -> None:
        self.model = SentenceTransformer(MODEL_NAME)

        df = pd.read_csv(CLEAN_PATH)
        df["id"] = df["surah_no"].astype(str) + ":" + df["ayah_no_surah"].astype(str)
        self.meta: dict[str, dict[str, Any]] = {
            row["id"]: {k: row[k] for k in META_COLUMNS}
            for row in df[["id", *META_COLUMNS]].to_dict(orient="records")
        }
        n_words = dict(zip(df["id"], df["ayah_en"].str.split().str.len(), strict=True))

        # Allow the API to run before clustering has been done.
        data = json.loads(CLUSTERS_PATH.read_text()) if CLUSTERS_PATH.exists() else EMPTY
        self.clusters: dict[int, dict[str, Any]] = {c["id"]: c for c in data["clusters"]}
        self.assignments: dict[str, dict[str, Any]] = data["assignments"]
        self.n_noise: int = data.get("n_noise", 0)
        self.n_subthemes: int = data.get("n_subthemes", 0)
        self.n_overlapping: int = data.get("n_overlapping_ayat", 0)
        self.subthemes: dict[str, dict[str, Any]] = {
            s["id"]: s for c in self.clusters.values() for s in c.get("subthemes", [])
        }

        # Resolve preview ayat once, so list endpoints need no Chroma round-trip per request.
        preview_ids = [c["representative_ids"][0] for c in self.clusters.values()]
        preview_ids += [s["representative_ids"][0] for s in self.subthemes.values()]
        previews = {a.id: a for a in self.get_ayat(list(dict.fromkeys(preview_ids)))}
        self.samples: dict[int, Ayah] = {
            cid: previews[c["representative_ids"][0]] for cid, c in self.clusters.items()
        }
        self.sub_samples: dict[str, Ayah] = {
            sid: previews[s["representative_ids"][0]] for sid, s in self.subthemes.items()
        }

        # Verse vectors, held in memory (6236 x 1024 float32 = 25 MB) so "nearest in meaning"
        # is an exact matmul rather than an approximate Chroma query.
        self.vectors: np.ndarray = np.load(EMBEDDINGS_PATH)
        self.vector_ids: list[str] = json.loads(EMBEDDING_IDS_PATH.read_text())
        self.row_of: dict[str, int] = {a: i for i, a in enumerate(self.vector_ids)}
        # Word counts in vector order, so the length filter is a boolean mask rather than a query.
        self.n_words: np.ndarray = np.array([n_words[a] for a in self.vector_ids], dtype=np.int32)
        self.sim_baseline: np.ndarray = self._calibration_sample()

    @property
    def count(self) -> int:
        return len(self.vector_ids)

    # -- helpers -----------------------------------------------------------------

    def _label(self, cluster_id: int | None) -> str | None:
        c = self.clusters.get(cluster_id) if cluster_id is not None else None
        return c["label"] if c else None

    def _label_ar(self, cluster_id: int | None) -> str | None:
        c = self.clusters.get(cluster_id) if cluster_id is not None else None
        return c.get("label_ar") if c else None

    def _membership(self, ayah_id: str) -> dict[str, Any]:
        """Primary theme, subtheme, and secondary themes for one ayah."""
        a = self.assignments.get(ayah_id) or {}
        cluster_id = a.get("theme")
        sub_id = a.get("subtheme")
        sub = self.subthemes.get(sub_id) if sub_id else None
        return {
            "cluster_id": cluster_id,
            "cluster_label": self._label(cluster_id),
            "cluster_label_ar": self._label_ar(cluster_id),
            "subtheme_id": sub_id,
            "subtheme_label": sub["label"] if sub else None,
            "subtheme_label_ar": sub.get("label_ar") if sub else None,
            "also": [
                ThemeRef(id=t, label=self._label(t) or "", label_ar=self._label_ar(t))
                for t in a.get("also", [])
                if t in self.clusters
            ],
        }

    def _to_ayah(self, ayah_id: str, meta: dict[str, Any]) -> Ayah:
        return Ayah(id=ayah_id, **self._membership(ayah_id), **meta)

    def get_ayat(self, ids: list[str]) -> list[Ayah]:
        """Fetch ayat by id, preserving the order of `ids` and skipping any that do not exist."""
        return [self._to_ayah(i, self.meta[i]) for i in ids if i in self.meta]

    # -- search ----------------------------------------------------------------------

    def _passage(self, hits: list[tuple[str, dict[str, Any], float]]) -> SearchResult:
        """Collapse consecutive hits from one surah into a single result."""
        hits = sorted(hits, key=lambda h: h[1]["ayah_no_surah"])
        first, last = hits[0][1], hits[-1][1]
        best_id, _, best_score = max(hits, key=lambda h: h[2])
        start, end = first["ayah_no_surah"], last["ayah_no_surah"]
        ref_nums = f"{start}" if start == end else f"{start}-{end}"
        return SearchResult(
            id=f"{first['surah_no']}:{ref_nums}",
            reference=f"{first['surah_name_roman']} {first['surah_no']}:{ref_nums}",
            reference_ar=arabic_ref(first["surah_name_ar"], first["surah_no"], ref_nums),
            ayah_ids=[h[0] for h in hits],
            surah_no=first["surah_no"],
            surah_name_en=first["surah_name_en"],
            surah_name_ar=first["surah_name_ar"],
            surah_name_roman=first["surah_name_roman"],
            ayah_no_start=start,
            ayah_no_end=end,
            ayah_ar=" ".join(h[1]["ayah_ar"] for h in hits),
            ayah_en=" ".join(h[1]["ayah_en"] for h in hits),
            segments=[
                VerseSegment(
                    id=h[0],
                    ayah_no_surah=h[1]["ayah_no_surah"],
                    ayah_ar=h[1]["ayah_ar"],
                    ayah_en=h[1]["ayah_en"],
                )
                for h in hits
            ],
            juz_no=first["juz_no"],
            place_of_revelation=first["place_of_revelation"],
            score=round(best_score, 4),
            **self._membership(best_id),
        )

    def _hits(self, probes: list[str], n_results: int, min_words: int) -> list[Hit]:
        """Query with several probes at once, keeping each ayah's best score across them.

        Vectors are L2-normalised, so the dot product IS the cosine similarity.
        """
        embeddings = self.model.encode(
            [f"query: {t}" for t in probes], normalize_embeddings=True, convert_to_numpy=True
        )
        sims = self.vectors @ embeddings.T  # (n_ayat, n_probes)
        sims[self.n_words < min_words] = -1.0  # fragments embed vaguely; keep them out of results

        take = min(n_results, len(self.vector_ids))
        best: dict[str, Hit] = {}
        for col in range(sims.shape[1]):
            column = sims[:, col]
            top = np.argpartition(-column, take - 1)[:take]
            for row in top:
                score = float(column[row])
                if score < 0:
                    continue  # a masked-out fragment, reached only on a tiny corpus
                ayah_id = self.vector_ids[row]
                if ayah_id not in best or score > best[ayah_id][2]:
                    best[ayah_id] = (ayah_id, self.meta[ayah_id], score)
        return list(best.values())

    def _passages(self, hits: list[Hit], limit: int) -> list[SearchResult]:
        passages = [self._passage(run) for run in group_consecutive(hits)]
        passages.sort(key=lambda p: -p.score)
        return passages[:limit]

    def search(self, query: str, limit: int) -> list[SearchResult]:
        """Plain semantic search: one probe, the reader's own words.

        There used to be a "verses about " prefix on queries under five words. It was never
        validated and measurement showed it HURT — on "I can't stop worrying about the future"
        it pushed 2:155 from rank 170 down to 1049 — so it is gone. Reaching several facets of a
        question is `search_probes`' job, and it does it with probes Claude writes.
        """
        return self._passages(self._hits([query], limit * CANDIDATE_MULTIPLIER, MIN_WORDS), limit)

    def search_probes(self, probes: list[str], limit: int) -> list[SearchResult]:
        """Retrieval for the answer path: several probes unioned, and a looser length floor.

        One query vector is one point in the space, so it cannot reach several passages that
        each answer a different facet of the same question. Probes fix that; see ANSWER_MIN_WORDS
        for why the floor differs from plain search.
        """
        per_probe = max(limit, (limit * CANDIDATE_MULTIPLIER) // max(len(probes), 1))
        return self._passages(self._hits(probes, per_probe, ANSWER_MIN_WORDS), limit)

    # -- clusters ---------------------------------------------------------------------

    def summary(self, cluster_id: int) -> dict[str, Any]:
        """Cluster metadata plus its sample ayah, shaped for ClusterSummary."""
        c = self.clusters[cluster_id]
        return {
            "id": c["id"],
            "label": c["label"],
            "label_ar": c.get("label_ar"),
            "label_source": c["label_source"],
            "description": c.get("description"),
            "description_ar": c.get("description_ar"),
            "keywords": c["keywords"],
            "size": c["size"],
            "n_also": c.get("n_also", 0),
            "n_core": c["n_core"],
            "n_subthemes": len(c.get("subthemes", [])),
            "top_surahs": c["top_surahs"],
            "meccan_share": c["meccan_share"],
            "related": [
                RelatedTheme(
                    id=r["id"],
                    label=self._label(r["id"]) or "",
                    label_ar=self._label_ar(r["id"]),
                    similarity=r["similarity"],
                )
                for r in c.get("related", [])
                if r["id"] in self.clusters
            ],
            "sample": self.samples[cluster_id],
        }

    def subtheme_summaries(self, cluster_id: int) -> list[SubthemeSummary]:
        return [
            SubthemeSummary(
                id=s["id"],
                label=s["label"],
                label_ar=s.get("label_ar"),
                label_source=s["label_source"],
                description=s.get("description"),
                keywords=s["keywords"],
                size=s["size"],
                sample=self.sub_samples[s["id"]],
            )
            for s in self.clusters[cluster_id].get("subthemes", [])
        ]

    def representative(self, cluster_id: int, n: int = 5) -> list[Ayah]:
        return self.get_ayat(self.clusters[cluster_id]["representative_ids"][:n])

    def member_ids(
        self, cluster_id: int, subtheme_id: str | None = None, membership: str = "primary"
    ) -> list[str]:
        """Member ayah ids for a theme or subtheme, in Quran order."""
        cluster = self.clusters[cluster_id]
        if subtheme_id is not None:
            return sorted(self.subthemes[subtheme_id]["ayah_ids"], key=_sort_key)
        ids: list[str] = []
        if membership in ("primary", "all"):
            ids += cluster["ayah_ids"]
        if membership in ("also", "all"):
            ids += cluster.get("also_ayah_ids", [])
        return sorted(dict.fromkeys(ids), key=_sort_key)

    # -- nearest in meaning -----------------------------------------------------------

    def _calibration_sample(self) -> np.ndarray:
        """Sorted similarities between random verse pairs, for percentile lookup."""
        rng = np.random.default_rng(CALIBRATION_SEED)
        n = min(CALIBRATION_SAMPLE, len(self.vectors))
        sample = self.vectors[rng.choice(len(self.vectors), n, replace=False)]
        pairs = (sample @ sample.T)[np.triu_indices(n, 1)]
        pairs.sort()
        return pairs

    def closeness(self, similarity: float) -> float:
        """Where this similarity falls in the distribution of random verse pairs, as a percent."""
        rank = int(np.searchsorted(self.sim_baseline, similarity))
        return round(100.0 * rank / len(self.sim_baseline), 3)

    def nearest(self, ayah_id: str, k: int = 5) -> list[Neighbor]:
        """The k verses closest to `ayah_id` in embedding space, excluding itself."""
        row = self.row_of.get(ayah_id)
        if row is None:
            return []
        sims = self.vectors @ self.vectors[row]
        sims[row] = -1.0
        top = np.argsort(-sims)[:k]

        neighbors: list[Neighbor] = []
        for rank, j in enumerate(top, start=1):
            nid = self.vector_ids[j]
            ayah = self.get_ayat([nid])
            if not ayah:
                continue
            a = ayah[0]
            neighbors.append(
                Neighbor(
                    id=a.id,
                    reference=f"{a.surah_name_roman} {a.surah_no}:{a.ayah_no_surah}",
                    reference_ar=arabic_ref(a.surah_name_ar, a.surah_no, str(a.ayah_no_surah)),
                    surah_no=a.surah_no,
                    ayah_no_surah=a.ayah_no_surah,
                    surah_name_roman=a.surah_name_roman,
                    ayah_ar=a.ayah_ar,
                    ayah_en=a.ayah_en,
                    juz_no=a.juz_no,
                    place_of_revelation=a.place_of_revelation,
                    rank=rank,
                    similarity=round(float(sims[j]), 4),
                    closeness=self.closeness(float(sims[j])),
                    cluster_label=a.cluster_label,
                    cluster_label_ar=a.cluster_label_ar,
                    subtheme_label=a.subtheme_label,
                    subtheme_label_ar=a.subtheme_label_ar,
                )
            )
        return neighbors
