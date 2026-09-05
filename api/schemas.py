"""Pydantic models for API responses."""

from pydantic import BaseModel, Field


class ThemeRef(BaseModel):
    """A pointer to a theme, used for secondary memberships and related-theme edges."""

    id: int
    label: str
    label_ar: str | None = Field(default=None, description="Arabic name, for the Arabic interface")


class RelatedTheme(ThemeRef):
    similarity: float = Field(ge=-1, le=1, description="Cosine similarity between centroids")


class Ayah(BaseModel):
    id: str = Field(description="'surah:ayah', e.g. '2:255'")
    surah_no: int
    ayah_no_surah: int
    ayah_no_quran: int
    surah_name_en: str
    surah_name_ar: str
    surah_name_roman: str
    ayah_ar: str
    ayah_en: str
    juz_no: int
    place_of_revelation: str
    cluster_id: int | None = Field(default=None, description="Primary theme")
    cluster_label: str | None = None
    cluster_label_ar: str | None = None
    subtheme_id: str | None = Field(default=None, description="e.g. '0.3'")
    subtheme_label: str | None = None
    subtheme_label_ar: str | None = None
    also: list[ThemeRef] = Field(
        default_factory=list, description="Other themes this ayah also belongs to"
    )


class VerseSegment(BaseModel):
    """One ayah inside a passage, so the client can set a verse marker after each."""

    id: str
    ayah_no_surah: int
    ayah_ar: str
    ayah_en: str


class SearchResult(BaseModel):
    """One search hit: a single ayah, or a passage of consecutive ayat collapsed into one card."""

    id: str = Field(description="'surah:ayah' or 'surah:start-end', e.g. '7:19-21'")
    reference: str = Field(description='Display reference, e.g. "Al-A\'raf 7:19-21"')
    reference_ar: str = Field(description='The same in Arabic, e.g. "الأعراف ٧:١٩-٢١"')
    ayah_ids: list[str] = Field(description="Every ayah in the passage, in order")
    surah_no: int
    surah_name_en: str
    surah_name_ar: str
    surah_name_roman: str
    ayah_no_start: int
    ayah_no_end: int
    ayah_ar: str = Field(description="Arabic of all ayat in the passage, joined")
    ayah_en: str = Field(description="English of all ayat in the passage, joined")
    segments: list[VerseSegment] = Field(description="The passage's ayat, individually")
    juz_no: int
    place_of_revelation: str
    score: float = Field(description="Best cosine similarity among the passage's ayat, in [0, 1]")
    cluster_id: int | None = None
    cluster_label: str | None = None
    cluster_label_ar: str | None = None
    subtheme_id: str | None = None
    subtheme_label: str | None = None
    subtheme_label_ar: str | None = None
    also: list[ThemeRef] = Field(default_factory=list)


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]


class SubthemeSummary(BaseModel):
    id: str = Field(description="'theme.sub', e.g. '0.3'")
    label: str
    label_ar: str | None = None
    label_source: str
    description: str | None = None
    keywords: list[str]
    size: int
    sample: Ayah = Field(description="Most representative ayah, for previews")


class ClusterSummary(BaseModel):
    id: int
    label: str
    label_ar: str | None = None
    label_source: str = Field(
        description="'claude' for generated theme names, 'keywords' for fallback"
    )
    description: str | None = None
    description_ar: str | None = None
    keywords: list[str]
    size: int = Field(description="Ayat whose PRIMARY theme this is")
    n_also: int = Field(description="Ayat that belong to this theme as a secondary membership")
    n_core: int = Field(
        description="Ayat HDBSCAN placed directly; the rest were attached by nearest centroid"
    )
    n_subthemes: int
    top_surahs: list[str]
    meccan_share: float = Field(ge=0, le=1)
    related: list[RelatedTheme] = Field(description="Nearest other themes, for the graph view")
    sample: Ayah = Field(description="The single most representative ayah, for card previews")


class ClusterListResponse(BaseModel):
    n_clusters: int
    n_subthemes: int
    n_noise: int = Field(
        description="Ayat HDBSCAN left unassigned before nearest-centroid attachment"
    )
    n_overlapping_ayat: int = Field(description="Ayat belonging to more than one theme")
    total_ayat: int
    clusters: list[ClusterSummary]


class ClusterDetail(ClusterSummary):
    """Theme metadata, its subthemes, and its most representative ayat.

    The full member list is NOT included: fetch it from /clusters/{id}/ayat, which paginates.
    """

    subthemes: list[SubthemeSummary]
    representative: list[Ayah]


class AyatPage(BaseModel):
    cluster_id: int
    subtheme_id: str | None = None
    membership: str = Field(description="'primary', 'also', or 'all'")
    total: int
    offset: int
    limit: int
    ayat: list[Ayah]


class HealthResponse(BaseModel):
    status: str
    model: str
    ayat_indexed: int
    clusters: int
    subthemes: int
    composer: bool = Field(default=False, description="Whether Claude composition is available")
    spend: dict = Field(default_factory=dict, description="This month's composer spend and cap")


# -- verse neighbourhood ("nearest in meaning") -----------------------------------


class Neighbor(BaseModel):
    """One verse near another in embedding space, for the Trail graph and list."""

    id: str
    reference: str = Field(description='e.g. "Al-Baqarah 2:152"')
    reference_ar: str = Field(description='e.g. "البقرة ٢:١٥٢"')
    surah_no: int
    ayah_no_surah: int
    surah_name_roman: str
    ayah_ar: str
    ayah_en: str
    juz_no: int
    place_of_revelation: str
    rank: int = Field(ge=1, description="1 = nearest; the graph uses this as radius")
    similarity: float = Field(description="Raw cosine. Compressed; do not display directly")
    closeness: float = Field(
        ge=0,
        le=100,
        description="Percentile of this pair against the global verse-pair distribution",
    )
    shares: str | None = Field(
        default=None, description="What the two verses have in common; generated, may be absent"
    )
    cluster_label: str | None = None
    cluster_label_ar: str | None = None
    subtheme_label: str | None = None
    subtheme_label_ar: str | None = None


class NearestResponse(BaseModel):
    ayah: Ayah
    neighbors: list[Neighbor]
    generated: bool = Field(description="True when the `shares` lines were composed by Claude")


# -- the composed reading ---------------------------------------------------------


class AnswerPassage(SearchResult):
    """A search passage the composer chose, with its place in the reading."""

    roman: str = Field(description="Position in the reading: i, ii, iii, iv")
    move: str = Field(default="", description="What this passage does; empty when not generated")
    why: str = Field(default="", description="Why it belongs; empty when not generated")


class NearMiss(BaseModel):
    id: str
    reference: str
    reference_ar: str = ""
    note: str = Field(description="Why it was a candidate but left out")


class AnswerResponse(BaseModel):
    query: str
    reading: str | None = Field(default=None, description="The synthesis; None when not generated")
    confidence: int = Field(default=0, ge=0, le=5)
    n_candidates: int
    passages: list[AnswerPassage]
    near_misses: list[NearMiss] = Field(default_factory=list)
    generated: bool = Field(description="False when falling back to plain ranked search")
    reason: str | None = Field(default=None, description="Why generation was skipped, if it was")
