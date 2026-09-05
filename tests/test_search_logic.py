"""Unit tests for search helpers that do not need the embedding model or ChromaDB."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from store import arabic_ref, group_consecutive  # noqa: E402


def hit(surah: int, ayah: int, score: float = 0.5):
    return (f"{surah}:{ayah}", {"surah_no": surah, "ayah_no_surah": ayah}, score)


def ranges(runs):
    """Each run as (surah, first ayah, last ayah), for readable assertions."""
    return [
        (r[0][1]["surah_no"], r[0][1]["ayah_no_surah"], r[-1][1]["ayah_no_surah"]) for r in runs
    ]


def test_empty_input():
    assert group_consecutive([]) == []


def test_single_hit_is_its_own_run():
    assert ranges(group_consecutive([hit(2, 255)])) == [(2, 255, 255)]


def test_consecutive_ayat_group_together():
    runs = group_consecutive([hit(7, 20), hit(7, 19), hit(7, 21)])
    assert ranges(runs) == [(7, 19, 21)]


def test_gap_splits_a_run():
    runs = group_consecutive([hit(7, 19), hit(7, 20), hit(7, 22)])
    assert ranges(runs) == [(7, 19, 20), (7, 22, 22)]


def test_surah_boundary_splits_even_when_numbers_are_adjacent():
    # 2:286 is the last ayah of Al-Baqarah and 3:1 the first of Ali 'Imran: not a passage.
    runs = group_consecutive([hit(2, 286), hit(3, 1)])
    assert ranges(runs) == [(2, 286, 286), (3, 1, 1)]


def test_same_ayah_number_in_different_surahs_does_not_group():
    runs = group_consecutive([hit(2, 5), hit(3, 5), hit(4, 5)])
    assert ranges(runs) == [(2, 5, 5), (3, 5, 5), (4, 5, 5)]


def test_input_order_does_not_matter():
    a = ranges(group_consecutive([hit(7, 21), hit(2, 3), hit(7, 19), hit(7, 20), hit(2, 4)]))
    b = ranges(group_consecutive([hit(2, 3), hit(2, 4), hit(7, 19), hit(7, 20), hit(7, 21)]))
    assert a == b == [(2, 3, 4), (7, 19, 21)]


# -- Arabic references -------------------------------------------------------------


def test_arabic_ref_uses_arabic_indic_digits():
    assert arabic_ref("البقرة", 2, "152") == "البقرة ٢:١٥٢"


def test_arabic_ref_converts_every_digit_in_a_range():
    assert arabic_ref("الشرح", 94, "5-6") == "الشرح ٩٤:٥-٦"


def test_arabic_ref_leaves_the_surah_name_alone():
    assert arabic_ref("آل عمران", 3, "7").startswith("آل عمران ")
