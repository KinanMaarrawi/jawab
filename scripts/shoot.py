"""Screenshot the running dev app so the UI can actually be reviewed.

Usage:  .venv/bin/python scripts/shoot.py [--tag before] [--width 1100]
Writes PNGs into .shots/ (gitignored). Requires the Vite dev server on :5173.
"""

import argparse
import sys
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".shots"
BASE = "http://localhost:5173"

PAGES = {
    "ask": "/",
    "answer": "/answer?q=I%20can%27t%20stop%20worrying%20about%20the%20future",
    "answer-ar": "/answer?q=" + quote("كيف أتوكل على الله؟"),
    "trail": "/trail/13:28",
    "themes": "/themes",
    "theme-detail": "/themes/0",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="now")
    ap.add_argument("--width", type=int, default=1100)
    ap.add_argument("--height", type=int, default=900)
    ap.add_argument("--themes", default="light,dark")
    ap.add_argument("--lang", default="ar", help="interface language to set before loading")
    ap.add_argument("--only", default=None, help="comma-separated page keys")
    ap.add_argument("--full", action="store_true", help="full-page instead of viewport")
    args = ap.parse_args()

    OUT.mkdir(exist_ok=True)
    pages = {k: v for k, v in PAGES.items() if not args.only or k in args.only.split(",")}
    written = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in args.themes.split(","):
            ctx = browser.new_context(
                viewport={"width": args.width, "height": args.height},
                device_scale_factor=2,
                color_scheme=theme,
            )
            ctx.add_init_script(
                f"try{{localStorage.setItem('theme','{theme}');"
                f"localStorage.setItem('lang','{args.lang}')}}catch(e){{}}"
            )
            page = ctx.new_page()
            errors: list[str] = []

            def note(text: str, sink: list[str] = errors) -> None:
                sink.append(text)

            page.on("console", lambda m: note(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: note(str(e)))
            for name, path in pages.items():
                page.goto(BASE + path, wait_until="networkidle")
                page.wait_for_timeout(1200)  # let fonts settle and animations finish
                dest = OUT / f"{args.tag}-{name}-{theme}-{args.lang}-{args.width}.png"
                page.screenshot(path=str(dest), full_page=args.full)
                written.append(dest.name)
            if errors:
                print(f"[{theme}] console errors:", *dict.fromkeys(errors), sep="\n  ")
            ctx.close()
        browser.close()
    print("\n".join(written))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"screenshot failed: {exc}\nIs the dev server running on :5173?")
