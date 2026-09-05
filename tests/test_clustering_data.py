"""Invariants for data/clusters.json — fast, no model load required."""

import json
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent.parent / "data" / "clusters.json"
TOTAL_AYAT = 6236

pytestmark = pytest.mark.skipif(not DATA.exists(), reason="run scripts/04_cluster.py first")


@pytest.fixture(scope="module")
def data() -> dict:
    return json.loads(DATA.read_text())


def test_every_ayah_has_exactly_one_primary_theme(data):
    primary = [a for c in data["clusters"] for a in c["ayah_ids"]]
    assert len(primary) == TOTAL_AYAT
    assert len(set(primary)) == TOTAL_AYAT, "an ayah appears as primary in two themes"


def test_assignments_cover_every_ayah_and_agree_with_theme_membership(data):
    assert len(data["assignments"]) == TOTAL_AYAT
    for cluster in data["clusters"]:
        for ayah_id in cluster["ayah_ids"]:
            assert data["assignments"][ayah_id]["theme"] == cluster["id"]


def test_secondary_membership_is_consistent_both_ways(data):
    by_theme = {c["id"]: set(c["also_ayah_ids"]) for c in data["clusters"]}
    for ayah_id, a in data["assignments"].items():
        assert a["theme"] not in a["also"], "primary theme repeated as secondary"
        assert len(set(a["also"])) == len(a["also"]), "duplicate secondary theme"
        for theme_id in a["also"]:
            assert ayah_id in by_theme[theme_id]
    for theme_id, ids in by_theme.items():
        for ayah_id in ids:
            assert theme_id in data["assignments"][ayah_id]["also"]


def test_subthemes_partition_their_parent_theme(data):
    for cluster in data["clusters"]:
        if not cluster["subthemes"]:
            continue
        members = [a for s in cluster["subthemes"] for a in s["ayah_ids"]]
        assert len(members) == len(set(members)), f"theme {cluster['id']}: ayah in two subthemes"
        assert set(members) == set(cluster["ayah_ids"]), (
            f"theme {cluster['id']}: subthemes do not cover the theme exactly"
        )
        for sub in cluster["subthemes"]:
            assert sub["id"].startswith(f"{cluster['id']}.")
            assert sub["size"] == len(sub["ayah_ids"])


def test_sizes_and_representatives_are_coherent(data):
    for cluster in data["clusters"]:
        assert cluster["size"] == len(cluster["ayah_ids"])
        assert cluster["n_also"] == len(cluster["also_ayah_ids"])
        assert 0 <= cluster["n_core"] <= cluster["size"]
        assert cluster["representative_ids"], "no representative ayat"
        assert set(cluster["representative_ids"]) <= set(cluster["ayah_ids"])
        for sub in cluster["subthemes"]:
            assert set(sub["representative_ids"]) <= set(sub["ayah_ids"])


def test_related_edges_point_at_real_other_themes(data):
    ids = {c["id"] for c in data["clusters"]}
    for cluster in data["clusters"]:
        for rel in cluster["related"]:
            assert rel["id"] in ids and rel["id"] != cluster["id"]
            assert -1.0 <= rel["similarity"] <= 1.0


def test_every_group_has_a_usable_label(data):
    for cluster in data["clusters"]:
        assert cluster["label"].strip(), f"theme {cluster['id']} has an empty label"
        names = [s["label"].strip() for s in cluster["subthemes"]]
        assert all(names), f"theme {cluster['id']} has a subtheme with an empty label"
        assert len(names) == len(set(names)), (
            f"theme {cluster['id']} has two subthemes with the same name"
        )


def test_claude_labels_carry_a_description(data):
    """A Claude-generated label without its one-line description would render as a bare title."""
    for cluster in data["clusters"]:
        for group in [cluster, *cluster["subthemes"]]:
            if group["label_source"] == "claude":
                assert (group.get("description") or "").strip(), (
                    f"{group['id']} is labelled by Claude but has no description"
                )


def test_theme_names_are_unique_and_do_not_collide_with_their_subthemes(data):
    names = [c["label"] for c in data["clusters"]]
    assert len(names) == len(set(names)), "two themes share a name"
    for cluster in data["clusters"]:
        clash = [s["label"] for s in cluster["subthemes"] if s["label"] == cluster["label"]]
        assert not clash, f"theme {cluster['id']} shares its name with subtheme {clash}"
