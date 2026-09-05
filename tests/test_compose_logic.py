"""Unit tests for the composer's pure helpers. No credential, no network, no model load."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from compose import _key, ayah_block, normalise, passage_block, to_near_misses  # noqa: E402
from schemas import Ayah, SearchResult, VerseSegment  # noqa: E402


def passage(pid: str = "94:5-6", **over) -> SearchResult:
    base = dict(
        id=pid,
        reference="Ash-Sharh 94:5-6",
        reference_ar="الشرح ٩٤:٥-٦",
        ayah_ids=["94:5", "94:6"],
        surah_no=94,
        surah_name_en="The Relief",
        surah_name_ar="الشرح",
        surah_name_roman="Ash-Sharh",
        ayah_no_start=5,
        ayah_no_end=6,
        ayah_ar="فإن مع العسر يسرا",
        ayah_en="So, surely with hardship comes ease.",
        segments=[VerseSegment(id="94:5", ayah_no_surah=5, ayah_ar="فإن", ayah_en="So,")],
        juz_no=30,
        place_of_revelation="Meccan",
        score=0.83,
        cluster_label="Revelation of the Quran",
        subtheme_label="Consolation",
    )
    return SearchResult(**{**base, **over})


def ayah() -> Ayah:
    return Ayah(
        id="13:28",
        surah_no=13,
        ayah_no_surah=28,
        ayah_no_quran=1735,
        surah_name_en="The Thunder",
        surah_name_ar="الرعد",
        surah_name_roman="Ar-Ra'd",
        ayah_ar="الذين آمنوا",
        ayah_en="Those who believe...",
        juz_no=13,
        place_of_revelation="Medinan",
        cluster_label="God's Kingdom and Oneness",
        subtheme_label="Hearts at Rest",
    )


# -- query normalisation: the cache is only useful if it folds incidental differences --


def test_normalise_folds_case_space_and_terminal_punctuation():
    variants = [
        "Patience during hardship",
        "  patience   during hardship  ",
        "patience during hardship?",
        "PATIENCE DURING HARDSHIP.",
    ]
    assert len({normalise(v) for v in variants}) == 1


def test_normalise_keeps_internal_punctuation():
    assert normalise("what's next") == "what's next"


def test_normalise_handles_arabic_question_mark():
    assert normalise("كيف أتوكل على الله؟") == "كيف أتوكل على الله"


# -- cache keys --


def test_key_is_stable_and_namespaced():
    assert _key("reading", "x") == _key("reading", "x")
    assert _key("reading", "x") != _key("trail", "x")
    assert _key("reading", "x").startswith("reading/")


def test_key_separates_different_payloads():
    assert _key("reading", "a") != _key("reading", "b")


# -- prompt blocks: the model must see the id it has to echo back, plus both scripts --


def test_passage_block_carries_id_reference_and_both_scripts():
    block = passage_block(passage())
    assert block.startswith("[94:5-6] Ash-Sharh 94:5-6")
    assert "Meccan, juz 30" in block
    assert "Revelation of the Quran · Consolation" in block
    assert "فإن مع العسر يسرا" in block
    assert "So, surely with hardship comes ease." in block


def test_ayah_block_builds_its_own_reference():
    assert ayah_block(ayah()).startswith("[13:28] Ar-Ra'd 13:28 — Medinan, juz 13")


def test_block_omits_theme_when_unlabelled():
    block = passage_block(passage(cluster_label=None, subtheme_label=None))
    assert block.splitlines()[0].endswith("juz 30")


# -- near misses: the composer echoes ids, and may invent one --


def test_to_near_misses_resolves_known_ids():
    by_id = {"94:5-6": passage()}
    out = to_near_misses([{"id": "94:5-6", "note": "too short"}], by_id)
    assert [(m.id, m.reference, m.reference_ar, m.note) for m in out] == [
        ("94:5-6", "Ash-Sharh 94:5-6", "الشرح ٩٤:٥-٦", "too short")
    ]


def test_to_near_misses_drops_ids_that_were_never_offered():
    out = to_near_misses([{"id": "2:255", "note": "hallucinated"}], {"94:5-6": passage()})
    assert out == []
