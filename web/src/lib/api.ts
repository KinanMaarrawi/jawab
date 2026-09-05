// Thin typed client for the FastAPI backend. In dev, Vite proxies /api -> http://localhost:8000.

export interface ThemeRef {
  id: number;
  label: string;
  label_ar: string | null;
}

export interface RelatedTheme extends ThemeRef {
  similarity: number;
}

export interface Ayah {
  id: string;
  surah_no: number;
  ayah_no_surah: number;
  ayah_no_quran: number;
  surah_name_en: string;
  surah_name_ar: string;
  surah_name_roman: string;
  ayah_ar: string;
  ayah_en: string;
  juz_no: number;
  place_of_revelation: string;
  cluster_id: number | null;
  cluster_label: string | null;
  cluster_label_ar: string | null;
  subtheme_id: string | null;
  subtheme_label: string | null;
  subtheme_label_ar: string | null;
  also: ThemeRef[];
}

export interface VerseSegment {
  id: string;
  ayah_no_surah: number;
  ayah_ar: string;
  ayah_en: string;
}

/** A search hit: one ayah, or a run of consecutive ayat from one surah collapsed into a passage. */
export interface SearchResult {
  id: string;
  reference: string;
  reference_ar: string;
  ayah_ids: string[];
  surah_no: number;
  surah_name_en: string;
  surah_name_ar: string;
  surah_name_roman: string;
  ayah_no_start: number;
  ayah_no_end: number;
  ayah_ar: string;
  ayah_en: string;
  segments: VerseSegment[];
  juz_no: number;
  place_of_revelation: string;
  score: number;
  cluster_id: number | null;
  cluster_label: string | null;
  cluster_label_ar: string | null;
  subtheme_id: string | null;
  subtheme_label: string | null;
  subtheme_label_ar: string | null;
  also: ThemeRef[];
}

export interface SubthemeSummary {
  id: string;
  label: string;
  label_ar: string | null;
  label_source: "claude" | "keywords";
  description: string | null;
  keywords: string[];
  size: number;
  sample: Ayah;
}

export interface ClusterSummary {
  id: number;
  label: string;
  label_ar: string | null;
  label_source: "claude" | "keywords";
  description: string | null;
  description_ar: string | null;
  keywords: string[];
  size: number;
  n_also: number;
  n_core: number;
  n_subthemes: number;
  top_surahs: string[];
  meccan_share: number;
  related: RelatedTheme[];
  sample: Ayah;
}

export interface ClusterDetail extends ClusterSummary {
  subthemes: SubthemeSummary[];
  representative: Ayah[];
}

export interface AyatPage {
  cluster_id: number;
  subtheme_id: string | null;
  membership: Membership;
  total: number;
  offset: number;
  limit: number;
  ayat: Ayah[];
}

export type Membership = "primary" | "also" | "all";

export interface ClusterListResponse {
  n_clusters: number;
  n_subthemes: number;
  n_noise: number;
  n_overlapping_ayat: number;
  total_ayat: number;
  clusters: ClusterSummary[];
}

// In dev this is "/api", which Vite proxies to the backend. A deployed frontend and backend are
// usually on different hosts, so the base is overridable at build time:
//   VITE_API_BASE=https://jawab-api.example.com npm run build
// Keep the default relative so a host that rewrites /api/* to the backend needs no config at all.
const BASE = import.meta.env.VITE_API_BASE ?? "/api";

/** Carries the status so a page can distinguish "does not exist" from "is broken". */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
  ) {
    super(detail);
    this.name = "ApiError";
  }

  get notFound() {
    return this.status === 404;
  }

  get rateLimited() {
    return this.status === 429;
  }
}

async function get<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`);
  } catch {
    throw new ApiError(0, "offline"); // network failure, not an HTTP status
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* a non-JSON error body; the status is all we have */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  search: (q: string, limit = 10) =>
    get<{ query: string; results: SearchResult[] }>(
      `/search?q=${encodeURIComponent(q)}&limit=${limit}`,
    ),
  answer: (q: string, lang = "en") =>
    get<AnswerResponse>(`/answer?q=${encodeURIComponent(q)}&lang=${lang}`),
  ayah: (id: string) => get<Ayah>(`/ayat/${encodeURIComponent(id)}`),
  nearest: (id: string, lang = "en", k = 5) =>
    get<NearestResponse>(`/ayat/${encodeURIComponent(id)}/nearest?k=${k}&lang=${lang}`),
  health: () => get<HealthResponse>("/health"),
  clusters: () => get<ClusterListResponse>("/clusters"),
  cluster: (id: number | string) => get<ClusterDetail>(`/clusters/${id}`),
  clusterAyat: (
    id: number | string,
    opts: { offset?: number; limit?: number; subtheme?: string | null; membership?: Membership } = {},
  ) => {
    const p = new URLSearchParams();
    p.set("offset", String(opts.offset ?? 0));
    p.set("limit", String(opts.limit ?? 50));
    if (opts.subtheme) p.set("subtheme", opts.subtheme);
    if (opts.membership) p.set("membership", opts.membership);
    return get<AyatPage>(`/clusters/${id}/ayat?${p}`);
  },
};

// -- the composed reading ----------------------------------------------------------

/** A passage the composer chose, with its place in the reading. `move`/`why` are "" when not generated. */
export interface AnswerPassage extends SearchResult {
  roman: string;
  move: string;
  why: string;
}

export interface NearMiss {
  id: string;
  reference: string;
  reference_ar: string;
  note: string;
}

export interface AnswerResponse {
  query: string;
  reading: string | null;
  confidence: number;
  n_candidates: number;
  passages: AnswerPassage[];
  near_misses: NearMiss[];
  generated: boolean;
  reason: string | null;
}

// -- nearest in meaning ------------------------------------------------------------

export interface Neighbor {
  id: string;
  reference: string;
  reference_ar: string;
  surah_no: number;
  ayah_no_surah: number;
  surah_name_roman: string;
  ayah_ar: string;
  ayah_en: string;
  juz_no: number;
  place_of_revelation: string;
  /** Position in the trail. Use this for the plot radius; `similarity` is too compressed to plot. */
  rank: number;
  similarity: number;
  /** Percentile against random verse pairs, 0-100. This is the number safe to show a reader. */
  closeness: number;
  shares: string | null;
  cluster_label: string | null;
  cluster_label_ar: string | null;
  subtheme_label: string | null;
  subtheme_label_ar: string | null;
}

export interface NearestResponse {
  ayah: Ayah;
  neighbors: Neighbor[];
  generated: boolean;
}

export interface HealthResponse {
  status: string;
  model: string;
  ayat_indexed: number;
  clusters: number;
  subthemes: number;
  composer: boolean;
  spend: { month: string; usd: number; calls: number; cap_usd: number; capped: boolean };
}
