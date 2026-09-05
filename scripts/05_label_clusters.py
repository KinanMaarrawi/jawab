"""Give themes and subthemes human-readable names with Claude.

Two passes over data/clusters.json:
  - Themes: one call per unlabelled theme, from its 15 most representative ayat.
  - Subthemes: one call per parent theme, labelling all of its subthemes together so Claude
    sees the siblings and picks names that actually distinguish them.

Results are written back into clusters.json after every call, so an interrupted run loses
nothing. Already-labelled entries are skipped unless --force is given.

Requires ANTHROPIC_API_KEY (or another credential the SDK resolves).
"""

import argparse
import json
import sys
from pathlib import Path

import anthropic
import pandas as pd
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CLEAN_PATH = DATA_DIR / "quran_clean.csv"
CLUSTERS_PATH = DATA_DIR / "clusters.json"

MODEL = "claude-opus-5"

NAMING_RULES = """Guidelines for the name:
- 2 to 5 words, Title Case, no trailing punctuation. Examples of the register wanted: \
"Stories of Moses", "God's Mercy and Forgiveness", "Marriage and Divorce", \
"The Day of Judgment", "Creation and Natural Signs", "Laws of Inheritance".
- Describe the subject matter, not the rhetorical form ("Warnings" or "Commands" alone are \
too vague).
- Prefer the conventional English names used in Quranic studies (e.g. "Hypocrites", \
"People of the Book", "Prophets and Messengers", "Hellfire", "Paradise").
- Do not include the words "Theme", "Cluster", "Verses", or "Ayat".

Guidelines for the description: one sentence, at most 25 words, plain English, describing what \
the verses are about. No hedging language like "appears to" or "seems to"."""

SYSTEM_THEME = f"""You are helping label thematic clusters of Quranic verses for a search and \
exploration tool. Each cluster was found automatically by embedding the English translation \
(Dr. Mustafa Khattab, The Clear Quran) and clustering. Clusters are broad and imperfect: some \
verses in a cluster may not fit the dominant theme. Name the dominant theme.

{NAMING_RULES}"""

SYSTEM_SUBTHEME = f"""You are helping label sub-topics within a broad thematic cluster of Quranic \
verses (Dr. Mustafa Khattab, The Clear Quran) for a search and exploration tool. The subgroups \
were found automatically by clustering within one parent theme, so they are all facets of that \
parent.

Name every subgroup you are given. The names must distinguish the subgroups FROM EACH OTHER, so \
be specific: do not simply restate the parent theme, and do not give two subgroups near-identical \
names. Where a subgroup is a recognisable topic in its own right (marriage, inheritance, fasting, \
pilgrimage, charity, warfare, a named prophet), use that topic as the name.

{NAMING_RULES}"""


class ThemeLabel(BaseModel):
    name: str = Field(description="Short Title Case name, 2-5 words")
    description: str = Field(description="One sentence, at most 25 words")


class SubthemeLabel(BaseModel):
    id: str = Field(description="The subgroup id exactly as given, e.g. '0.3'")
    name: str = Field(description="Short Title Case name, 2-5 words")
    description: str = Field(description="One sentence, at most 25 words")


class SubthemeLabels(BaseModel):
    subthemes: list[SubthemeLabel]


def verse_lines(ayah_ids: list[str], ayat: pd.DataFrame) -> list[str]:
    out = []
    for aid in ayah_ids:
        row = ayat.loc[aid]
        out.append(f"- [{row.surah_name_roman} {aid}] {row.ayah_en}")
    return out


def theme_prompt(theme: dict, ayat: pd.DataFrame) -> str:
    lines = [
        f"Cluster of {theme['size']} verses. "
        f"Most common surahs: {', '.join(theme['top_surahs'])}. "
        f"{theme['meccan_share']:.0%} Meccan. "
        f"Distinctive keywords: {', '.join(theme['keywords'])}.",
        "",
        "Most representative verses (closest to the cluster centre):",
        *verse_lines(theme["representative_ids"], ayat),
        "",
        "Name the theme and describe it.",
    ]
    return "\n".join(lines)


def subtheme_prompt(theme: dict, ayat: pd.DataFrame, n_verses: int) -> str:
    parent = theme.get("label") or " · ".join(theme["keywords"][:3])
    lines = [
        f'Parent theme: "{parent}".',
        f"It has {len(theme['subthemes'])} subgroups. Name each one.",
        "",
    ]
    for sub in theme["subthemes"]:
        lines.append(f"### Subgroup {sub['id']} — {sub['size']} verses")
        lines.append(f"Keywords: {', '.join(sub['keywords'])}")
        lines += verse_lines(sub["representative_ids"][:n_verses], ayat)
        lines.append("")
    lines.append("Return one entry per subgroup, using the subgroup ids exactly as given.")
    return "\n".join(lines)


def call(client: anthropic.Anthropic, system: str, prompt: str, schema: type[BaseModel]):
    response = client.messages.parse(
        model=MODEL,
        max_tokens=8000,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": prompt}],
        output_format=schema,
        output_config={"effort": "medium"},
    )
    if response.stop_reason == "refusal":
        raise RuntimeError(f"model refused: {response.stop_details}")
    assert response.parsed_output is not None
    return response.parsed_output


def dedupe(name: str, seen: dict[str, int]) -> str:
    """Two groups can legitimately get the same name; disambiguate so the UI stays clear."""
    name = name.strip().rstrip(".")
    if name in seen:
        seen[name] += 1
        return f"{name} ({seen[name]})"
    seen[name] = 1
    return name


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="relabel entries already labelled")
    parser.add_argument("--themes-only", action="store_true")
    parser.add_argument("--subthemes-only", action="store_true")
    parser.add_argument("--verses", type=int, default=6, help="verses per subtheme in the prompt")
    parser.add_argument("--limit", type=int, default=None, help="only process the first N groups")
    args = parser.parse_args()

    data = json.loads(CLUSTERS_PATH.read_text())
    df = pd.read_csv(CLEAN_PATH)
    df["id"] = df["surah_no"].astype(str) + ":" + df["ayah_no_surah"].astype(str)
    ayat = df.set_index("id")

    def save() -> None:
        CLUSTERS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1))

    themes = data["clusters"]
    todo_themes = (
        []
        if args.subthemes_only
        else [t for t in themes if args.force or t.get("label_source") != "claude"]
    )
    todo_subs = (
        []
        if args.themes_only
        else [
            t
            for t in themes
            if t["subthemes"]
            and (args.force or any(s.get("label_source") != "claude" for s in t["subthemes"]))
        ]
    )
    if args.limit:
        todo_themes, todo_subs = todo_themes[: args.limit], todo_subs[: args.limit]
    if not todo_themes and not todo_subs:
        print("Nothing to do: everything already has a Claude label (use --force to redo).")
        return

    try:
        client = anthropic.Anthropic()
    except (anthropic.AnthropicError, TypeError):
        sys.exit(
            "No Anthropic credentials found. Export ANTHROPIC_API_KEY (or run `ant auth login`) "
            "and retry. Labels stay as keyword placeholders until then."
        )

    n_calls = len(todo_themes) + len(todo_subs)
    print(
        f"{n_calls} call(s) to {MODEL}: {len(todo_themes)} themes, {len(todo_subs)} subtheme sets"
    )

    try:
        seen: dict[str, int] = {t["label"]: 1 for t in themes if t.get("label_source") == "claude"}
        for theme in todo_themes:
            label = call(client, SYSTEM_THEME, theme_prompt(theme, ayat), ThemeLabel)
            theme["label"] = dedupe(label.name, seen)
            theme["description"] = label.description.strip()
            theme["label_source"] = "claude"
            print(f"  [{theme['id']:>2}] n={theme['size']:<4} {theme['label']}")
            save()

        for theme in todo_subs:
            result = call(
                client,
                SYSTEM_SUBTHEME,
                subtheme_prompt(theme, ayat, args.verses),
                SubthemeLabels,
            )
            by_id = {s.id: s for s in result.subthemes}
            missing = [s["id"] for s in theme["subthemes"] if s["id"] not in by_id]
            if missing:
                print(f"     warning: no label returned for {missing}; leaving keywords")
            sub_seen: dict[str, int] = {}
            print(f"  [{theme['id']:>2}] {theme['label']}")
            for sub in theme["subthemes"]:
                got = by_id.get(sub["id"])
                if got is None:
                    continue
                sub["label"] = dedupe(got.name, sub_seen)
                sub["description"] = got.description.strip()
                sub["label_source"] = "claude"
                print(f"        {sub['id']:<6} n={sub['size']:<4} {sub['label']}")
            save()
    except (anthropic.AuthenticationError, TypeError):
        sys.exit("No valid Anthropic credentials. Export ANTHROPIC_API_KEY and retry.")
    except anthropic.RateLimitError as exc:
        sys.exit(f"Rate limited; progress saved. Re-run to continue. ({exc})")

    print(f"Done. Updated {CLUSTERS_PATH}")


if __name__ == "__main__":
    main()
