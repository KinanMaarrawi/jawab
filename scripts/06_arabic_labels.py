"""Give every theme and subtheme an Arabic name, for the Arabic interface.

One call per theme, naming the theme and all of its subthemes together so the wording stays
consistent within a theme and the siblings still distinguish each other. Writes `label_ar` (and
`description_ar` on themes) back into data/clusters.json after every call, so an interrupted run
loses nothing. Already-translated entries are skipped unless --force is given.

Requires ANTHROPIC_API_KEY, read from the environment or .env at the project root.
Roughly $0.20 for a full run of 31 themes.
"""

import argparse
import json
import sys
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
CLUSTERS_PATH = ROOT / "data" / "clusters.json"
load_dotenv(ROOT / ".env")

MODEL = "claude-sonnet-5"

SYSTEM = """You name Quranic themes in Arabic for a reading tool whose interface can be Arabic.

You are given a theme's English name and description and the English names of its subthemes. All
of them were written to describe groups of verses found by clustering. Give the Arabic name each
one should carry.

- Use the register of Quranic studies as an Arabic reader would expect it:
  قصص الأنبياء, يوم القيامة, بر الوالدين, الميراث, الصبر على المصائب.
  Prefer the conventional Arabic term for a topic over a literal translation of the English.
- 2 to 5 words. No definite article stacking that reads as a sentence, no trailing punctuation.
- Do NOT transliterate. Do not leave English words in.
- The subtheme names must still distinguish the subthemes FROM EACH OTHER, and must not simply
  restate the parent theme.
- The description is one sentence of plain Arabic, at most 25 words, saying what the verses
  are about."""


class SubLabel(BaseModel):
    id: str = Field(description="The subtheme id exactly as given, e.g. '0.3'")
    name_ar: str = Field(description="Arabic name, 2-5 words")


class ThemeLabels(BaseModel):
    name_ar: str = Field(description="Arabic name for the theme, 2-5 words")
    description_ar: str = Field(description="One plain Arabic sentence, at most 25 words")
    subthemes: list[SubLabel]


def prompt_for(theme: dict) -> str:
    lines = [
        f"Theme: {theme['label']}",
        f"Description: {theme.get('description') or '(none)'}",
        f"Size: {theme['size']} verses",
        "",
    ]
    if theme.get("subthemes"):
        lines.append("Its subthemes:")
        lines += [f"  [{s['id']}] {s['label']} — {s['size']} verses" for s in theme["subthemes"]]
        lines.append("")
        lines.append("Return an Arabic name for the theme and for every subtheme, ids as given.")
    else:
        lines.append("This theme has no subthemes. Return an empty subthemes list.")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--force", action="store_true", help="retranslate entries that already have one"
    )
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    data = json.loads(CLUSTERS_PATH.read_text())
    themes = data["clusters"]

    def done(t: dict) -> bool:
        return bool(t.get("label_ar")) and all(s.get("label_ar") for s in t.get("subthemes", []))

    todo = themes if args.force else [t for t in themes if not done(t)]
    if args.limit:
        todo = todo[: args.limit]
    if not todo:
        print("Nothing to do: everything already has an Arabic name (use --force to redo).")
        return

    try:
        client = anthropic.Anthropic()
        if not (client.api_key or client.auth_token):
            raise anthropic.AnthropicError("no credential")
    except (anthropic.AnthropicError, TypeError):
        sys.exit("No Anthropic credentials. Put ANTHROPIC_API_KEY in .env at the project root.")

    print(f"{len(todo)} call(s) to {MODEL}")
    for i, theme in enumerate(todo, start=1):
        response = client.messages.parse(
            model=MODEL,
            max_tokens=2000,
            system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt_for(theme)}],
            output_format=ThemeLabels,
            output_config={"effort": "medium"},
        )
        if response.stop_reason == "refusal" or response.parsed_output is None:
            print(f"  [{i}/{len(todo)}] {theme['label']}: skipped ({response.stop_reason})")
            continue
        out = response.parsed_output

        theme["label_ar"] = out.name_ar.strip()
        theme["description_ar"] = out.description_ar.strip()
        by_id = {s.id: s.name_ar.strip() for s in out.subthemes}
        for sub in theme.get("subthemes", []):
            if sub["id"] in by_id:
                sub["label_ar"] = by_id[sub["id"]]

        CLUSTERS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1))
        print(f"  [{i}/{len(todo)}] {theme['label']} → {theme['label_ar']}")

    missing = [s["id"] for t in themes for s in t.get("subthemes", []) if not s.get("label_ar")]
    print(
        f"\nDone. Themes without an Arabic name: {sum(1 for t in themes if not t.get('label_ar'))}"
    )
    print(f"Subthemes without one: {len(missing)}")


if __name__ == "__main__":
    main()
