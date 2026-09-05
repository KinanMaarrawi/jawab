"""Cluster ayah embeddings into themes, subthemes, and overlapping memberships.

Pipeline:
  1. UMAP 1024 -> DIMS dims (cosine). HDBSCAN density estimates fall apart at 1024-d, and
     UMAP preserves local neighbourhoods far better than PCA here. Reduced vectors are cached
     under data/cache/ so parameter sweeps are cheap.
  2. sklearn.cluster.HDBSCAN on the reduced vectors -> ~161 fine clusters.
  3. Merge clusters with similar centroids via Ward agglomerative clustering on the
     unit-normalised centroids. A plain cosine cut-off does not work here: E5 centroid
     similarities are compressed into ~0.85-0.97, so any single threshold either merges
     nothing or chains everything into one blob. `--merge-linkage complete` keeps that option.
  4. Attach every noise point to its nearest merged centroid, so each ayah has exactly one
     PRIMARY theme. `n_core` counts ayat HDBSCAN placed itself vs. ones attached here.
  5. Subdivide every theme with >= MIN_SUBDIVIDE_SIZE members by re-running UMAP + HDBSCAN
     within it. Subtheme noise is likewise attached to the nearest subtheme centroid.
  6. SECONDARY membership: an ayah also joins any subtheme (outside its primary theme) whose
     members it resembles more than `--overlap-percentile` of that subtheme's own members do.
     Absolute cosine margins are useless here (the median gap between an ayah's best and
     second-best theme is ~0.008), so the rule is calibrated per subtheme instead. Secondary
     subthemes roll up to secondary themes, capped at --max-secondary.
  7. Theme-to-theme cosine edges, for the future graph view.

Existing Claude labels are carried over by member overlap, so re-running does not discard them.
Writes data/clusters.json.
"""

import argparse
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import HDBSCAN, AgglomerativeClustering
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer
from sklearn.preprocessing import normalize
from umap import UMAP

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
CLEAN_PATH = DATA_DIR / "quran_clean.csv"
EMB_PATH = DATA_DIR / "embeddings.npy"
IDS_PATH = DATA_DIR / "embedding_ids.json"
OUT_PATH = DATA_DIR / "clusters.json"

N_REPRESENTATIVE = 15
N_SUB_REPRESENTATIVE = 10
N_KEYWORDS = 6
N_RELATED = 5
RELATED_FLOOR = 0.80

# Words that appear in a huge share of ayat and never distinguish a theme.
EXTRA_STOP_WORDS = {
    "allah", "lord", "say", "said", "surely", "indeed", "verily", "shall", "will", "thee",
    "thou", "thy", "prophet", "people", "believers", "things", "day", "come", "make", "know",
    "certainly", "truly", "did", "does", "let", "ye", "unto", "upon", "whoever", "matter",
    "way", "gave", "given", "like", "just", "believe", "believed", "disbelievers", "truth",
}  # fmt: skip
STOP_WORDS = list(ENGLISH_STOP_WORDS | EXTRA_STOP_WORDS)


def strip_glosses(text: str) -> str:
    """Remove the Clear Quran's ˹interpolated˺ glosses and punctuation."""
    text = re.sub(r"˹[^˺]*˺", " ", text)
    return re.sub(r"[^A-Za-z' ]+", " ", text)


def ctfidf_keywords(group_docs: list[str], all_docs: list[str], n: int) -> list[list[str]]:
    """Class-based TF-IDF (as in BERTopic): treat each group as one document."""
    vectorizer = CountVectorizer(stop_words=STOP_WORDS, min_df=3)
    vectorizer.fit(all_docs)
    counts = vectorizer.transform(group_docs).toarray().astype(np.float64)
    tf = counts / np.maximum(counts.sum(axis=1, keepdims=True), 1)
    avg_words = counts.sum() / max(len(group_docs), 1)
    df_ = (counts > 0).sum(axis=0)
    scores = tf * np.log1p(avg_words / np.maximum(df_, 1))
    terms = vectorizer.get_feature_names_out()
    return [[terms[i] for i in np.argsort(row)[::-1][:n] if row[i] > 0] for row in scores]


def umap_reduce(
    embeddings: np.ndarray, dims: int, neighbors: int, seed: int, tag: str = ""
) -> np.ndarray:
    """UMAP with an on-disk cache keyed by shape and parameters."""
    CACHE_DIR.mkdir(exist_ok=True)
    cache = CACHE_DIR / f"umap{tag}_d{dims}_nn{neighbors}_s{seed}_n{len(embeddings)}.npy"
    if cache.exists():
        return np.load(cache)
    neighbors = min(neighbors, max(2, len(embeddings) - 1))
    reduced = UMAP(
        n_components=min(dims, len(embeddings) - 2),
        n_neighbors=neighbors,
        min_dist=0.0,
        metric="cosine",
        random_state=seed,
    ).fit_transform(embeddings)
    np.save(cache, reduced)
    return reduced


def centroids_for(labels: np.ndarray, embeddings: np.ndarray) -> tuple[list[int], np.ndarray]:
    ids = sorted(c for c in set(labels.tolist()) if c != -1)
    cents = np.stack([embeddings[labels == c].mean(axis=0) for c in ids])
    return ids, normalize(cents)


def merge_similar(
    labels: np.ndarray, embeddings: np.ndarray, threshold: float, linkage: str = "ward"
) -> np.ndarray:
    """Merge HDBSCAN clusters with similar centroids.

    ward:     threshold is a Ward distance on unit-normalised centroids (~0.45 works well).
    complete: threshold is a cosine similarity; all members of a merged group must be >= it.
    """
    ids, cents = centroids_for(labels, embeddings)
    if len(ids) < 2 or threshold <= 0:
        return labels
    if linkage == "ward":
        agg = AgglomerativeClustering(
            n_clusters=None, linkage="ward", distance_threshold=threshold
        ).fit(cents)
    else:
        agg = AgglomerativeClustering(
            n_clusters=None, metric="cosine", linkage="complete", distance_threshold=1.0 - threshold
        ).fit(cents)
    mapping = {old: int(new) for old, new in zip(ids, agg.labels_, strict=True)}
    return np.array([mapping.get(int(c), -1) for c in labels])


def attach_noise(labels: np.ndarray, embeddings: np.ndarray) -> np.ndarray:
    """Attach every noise point (-1) to the nearest cluster centroid (cosine)."""
    ids, cents = centroids_for(labels, embeddings)
    noise = np.where(labels == -1)[0]
    if len(noise) == 0:
        return labels
    out = labels.copy()
    out[noise] = np.array(ids)[np.argmax(embeddings[noise] @ cents.T, axis=1)]
    return out


def subdivide(
    members: np.ndarray, embeddings: np.ndarray, args: argparse.Namespace
) -> np.ndarray | None:
    """Split one theme's members into subthemes. Returns per-member labels, or None."""
    if len(members) < args.min_subdivide:
        return None
    reduced = umap_reduce(embeddings[members], args.dims, args.neighbors, args.seed, tag="_sub")
    labels = HDBSCAN(
        min_cluster_size=args.sub_min_cluster_size,
        min_samples=args.min_samples,
        cluster_selection_method="eom",
    ).fit_predict(reduced)
    if len(set(labels.tolist()) - {-1}) < 2:
        return None
    return attach_noise(labels, embeddings[members])


def carry_over_labels(themes: list[dict], previous: dict | None) -> int:
    """Reuse Claude labels from a previous run by best member-overlap (Jaccard) match."""
    if not previous:
        return 0
    old = [c for c in previous.get("clusters", []) if c.get("label_source") == "claude"]
    if not old:
        return 0
    old_sets = [(c, set(c["ayah_ids"])) for c in old]
    carried = 0
    for theme in themes:
        new_set = set(theme["ayah_ids"])
        best, score = None, 0.0
        for cand, cand_set in old_sets:
            j = len(new_set & cand_set) / len(new_set | cand_set)
            if j > score:
                best, score = cand, j
        if best is not None and score >= 0.7:
            theme["label"] = best["label"]
            theme["description"] = best.get("description")
            theme["label_source"] = "claude"
            carried += 1
    return carried


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--min-cluster-size", type=int, default=10)
    parser.add_argument("--min-samples", type=int, default=3)
    parser.add_argument("--dims", type=int, default=5, help="UMAP output dims")
    parser.add_argument("--neighbors", type=int, default=15, help="UMAP n_neighbors")
    parser.add_argument("--method", choices=["eom", "leaf"], default="eom")
    parser.add_argument("--merge-linkage", choices=["ward", "complete"], default="ward")
    parser.add_argument("--epsilon", type=float, default=0.0, help="cluster_selection_epsilon")
    parser.add_argument(
        "--merge-threshold",
        type=float,
        default=0.45,
        help="ward: distance threshold (0 = never merge); complete: min cosine similarity",
    )
    parser.add_argument(
        "--min-subdivide",
        type=int,
        default=120,
        help="only themes with at least this many ayat get subthemes",
    )
    parser.add_argument("--sub-min-cluster-size", type=int, default=15)
    parser.add_argument(
        "--overlap-percentile",
        type=float,
        default=60.0,
        help="an ayah joins a subtheme it resembles more than this %% of its members",
    )
    parser.add_argument(
        "--max-secondary",
        type=int,
        default=3,
        help="cap on extra themes per ayah (0 disables overlap)",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--dry-run", action="store_true", help="print stats, do not write")
    args = parser.parse_args()

    embeddings = np.load(EMB_PATH)
    ids = json.loads(IDS_PATH.read_text())
    df = pd.read_csv(CLEAN_PATH)
    df["id"] = df["surah_no"].astype(str) + ":" + df["ayah_no_surah"].astype(str)
    df = df.set_index("id").loc[ids]
    assert len(df) == len(embeddings)

    # -- stage 1-4: primary hard assignment -------------------------------------------
    reduced = umap_reduce(embeddings, args.dims, args.neighbors, args.seed)
    raw = HDBSCAN(
        min_cluster_size=args.min_cluster_size,
        min_samples=args.min_samples,
        cluster_selection_epsilon=args.epsilon,
        cluster_selection_method=args.method,
    ).fit_predict(reduced)
    n_raw = len(set(raw.tolist()) - {-1})
    n_noise = int((raw == -1).sum())
    merged = merge_similar(raw, embeddings, args.merge_threshold, args.merge_linkage)
    primary = attach_noise(merged, embeddings)

    # Renumber themes largest-first.
    order = sorted(set(primary.tolist()), key=lambda c: -int((primary == c).sum()))
    primary = np.array([order.index(int(c)) for c in primary])
    n_themes = len(order)
    print(
        f"stage 1-4: {n_raw} fine clusters, {n_noise} noise ({n_noise / len(raw):.0%}) "
        f"-> {n_themes} themes"
    )

    # -- stage 5: subthemes -----------------------------------------------------------
    sub_of: dict[int, np.ndarray] = {}
    for t in range(n_themes):
        members = np.where(primary == t)[0]
        labels = subdivide(members, embeddings, args)
        if labels is not None:
            sub_of[t] = labels
    n_sub = sum(len(set(v.tolist())) for v in sub_of.values())
    print(f"stage 5: {len(sub_of)}/{n_themes} themes subdivided into {n_sub} subthemes")

    # Flat list of (theme, subtheme_index, member positions) for overlap scoring.
    units: list[tuple[int, int, np.ndarray]] = []
    for t in range(n_themes):
        members = np.where(primary == t)[0]
        if t in sub_of:
            for s in sorted(set(sub_of[t].tolist())):
                units.append((t, s, members[sub_of[t] == s]))
        else:
            units.append((t, 0, members))
    unit_cents = normalize(np.stack([embeddings[m].mean(axis=0) for _, _, m in units]))

    # -- stage 6: secondary membership ------------------------------------------------
    secondary: list[list[int]] = [[] for _ in ids]
    if args.max_secondary > 0:
        sims = embeddings @ unit_cents.T
        # Per-unit bar: how close its own members sit to its centroid.
        bar = np.array(
            [
                np.percentile(sims[m, u], args.overlap_percentile)
                for u, (_, _, m) in enumerate(units)
            ]
        )
        qualifies = sims >= bar[None, :]
        for i in range(len(ids)):
            cand: dict[int, float] = {}
            for u in np.where(qualifies[i])[0]:
                t = units[u][0]
                if t != primary[i]:
                    cand[t] = max(cand.get(t, 0.0), float(sims[i, u]))
            for t, _ in sorted(cand.items(), key=lambda kv: -kv[1])[: args.max_secondary]:
                secondary[i].append(t)
    n_overlap = sum(1 for s in secondary if s)
    print(
        f"stage 6: {n_overlap} ayat ({n_overlap / len(ids):.0%}) also belong to another theme; "
        f"mean extra memberships = {sum(len(s) for s in secondary) / len(ids):.2f}"
    )
    if args.dry_run:
        return

    # -- assemble ---------------------------------------------------------------------
    cleaned = [strip_glosses(t) for t in df["ayah_en"]]
    theme_docs = [" ".join(cleaned[i] for i in np.where(primary == t)[0]) for t in range(n_themes)]
    theme_kws = ctfidf_keywords(theme_docs, cleaned, N_KEYWORDS)
    unit_docs = [" ".join(cleaned[i] for i in m) for _, _, m in units]
    unit_kws = ctfidf_keywords(unit_docs, cleaned, N_KEYWORDS)

    def by_centroid(members: np.ndarray, k: int) -> list[str]:
        centroid = normalize(embeddings[members].mean(axis=0).reshape(1, -1))[0]
        return [ids[i] for i in members[np.argsort(-(embeddings[members] @ centroid))][:k]]

    def in_order(members) -> list[str]:
        return sorted((ids[i] for i in members), key=lambda s: tuple(map(int, s.split(":"))))

    theme_cents = normalize(
        np.stack([embeddings[primary == t].mean(axis=0) for t in range(n_themes)])
    )
    theme_sims = theme_cents @ theme_cents.T
    np.fill_diagonal(theme_sims, -1.0)

    themes = []
    for t in range(n_themes):
        members = np.where(primary == t)[0]
        also = [ids[i] for i in range(len(ids)) if t in secondary[i]]
        sub_entries = []
        for u, (tt, s, m) in enumerate(units):
            if tt != t or t not in sub_of:
                continue
            sub_entries.append(
                {
                    "id": f"{t}.{s}",
                    "label": " · ".join(k.title() for k in unit_kws[u][:3]),
                    "label_source": "keywords",
                    "description": None,
                    "keywords": unit_kws[u],
                    "size": int(len(m)),
                    "representative_ids": by_centroid(m, N_SUB_REPRESENTATIVE),
                    "ayah_ids": in_order(m),
                }
            )
        sub_entries.sort(key=lambda s: -s["size"])
        related = [
            {"id": int(j), "similarity": round(float(theme_sims[t, j]), 4)}
            for j in np.argsort(-theme_sims[t])[:N_RELATED]
            if theme_sims[t, j] >= RELATED_FLOOR
        ]
        sub = df.iloc[members]
        themes.append(
            {
                "id": t,
                "label": " · ".join(k.title() for k in theme_kws[t][:3]),
                "label_source": "keywords",
                "description": None,
                "keywords": theme_kws[t],
                "size": int(len(members)),
                "n_core": int((merged[members] != -1).sum()),
                "n_also": len(also),
                "representative_ids": by_centroid(members, N_REPRESENTATIVE),
                "top_surahs": sub["surah_name_roman"].value_counts().head(3).index.tolist(),
                "meccan_share": round(float((sub["place_of_revelation"] == "Meccan").mean()), 3),
                "related": related,
                "subthemes": sub_entries,
                "ayah_ids": in_order(members),
                "also_ayah_ids": also,
            }
        )

    previous = json.loads(OUT_PATH.read_text()) if OUT_PATH.exists() else None
    carried = carry_over_labels(themes, previous)
    print(f"carried over {carried}/{n_themes} Claude theme labels from the previous run")

    sub_index = {a: s["id"] for th in themes for s in th["subthemes"] for a in s["ayah_ids"]}
    assignments = {
        ids[i]: {
            "theme": int(primary[i]),
            "subtheme": sub_index.get(ids[i]),
            "also": secondary[i],
        }
        for i in range(len(ids))
    }
    assert len(assignments) == len(ids)
    assert sum(t["size"] for t in themes) == len(ids)

    OUT_PATH.write_text(
        json.dumps(
            {
                "params": vars(args) | {"script": "04_cluster.py"},
                "n_clusters": n_themes,
                "n_subthemes": n_sub,
                "n_raw_clusters": n_raw,
                "n_noise": n_noise,
                "n_overlapping_ayat": n_overlap,
                "clusters": themes,
                "assignments": assignments,
            },
            ensure_ascii=False,
            indent=1,
        )
    )
    print(f"Wrote {OUT_PATH}")
    for t in themes:
        print(
            f"  [{t['id']:>2}] n={t['size']:<4} +{t['n_also']:<4} "
            f"subs={len(t['subthemes']):<2} {t['label']}"
        )


if __name__ == "__main__":
    main()
