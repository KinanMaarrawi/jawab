"""Produce the curated screenshots the README uses. Not the review screenshotter — that is
`shoot.py`, which dumps everything. This picks five framed views and optimises them for GitHub.

    .venv/bin/python scripts/readme_shots.py     # needs the built app on :4173 and the API on :8000
"""

import sys
from pathlib import Path
from urllib.parse import quote

from PIL import Image
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:4173"  # the production build; vite preview binds IPv4 only via --host
OUT = Path(__file__).resolve().parent.parent / "docs"
MAX_WIDTH = 1800  # wider than GitHub renders, sharp on retina, still a reasonable file

# name -> (path, lang, scheme, viewport height)
SHOTS = {
    "ask": ("/", "ar", "light", 860),
    "answer": ("/answer?q=" + quote("I can't stop worrying about the future"), "en", "light", 1180),
    "answer-arabic": ("/answer?q=" + quote("كيف أتوكل على الله؟"), "ar", "dark", 1180),
    "trail": ("/trail/13:28", "en", "dark", 1150),
    "themes": ("/themes", "ar", "light", 1000),
}


def optimise(path: Path) -> None:
    """Downscale to MAX_WIDTH and re-encode; a 2x capture is far larger than a README needs."""
    with Image.open(path) as im:
        if im.width > MAX_WIDTH:
            im = im.resize((MAX_WIDTH, round(im.height * MAX_WIDTH / im.width)), Image.LANCZOS)
        im.convert("RGB").save(path, "PNG", optimize=True)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for name, (path, lang, scheme, height) in SHOTS.items():
            ctx = browser.new_context(
                viewport={"width": 1440, "height": height},
                device_scale_factor=2,
                color_scheme=scheme,
            )
            ctx.add_init_script(
                f"try{{localStorage.setItem('theme','{scheme}');"
                f"localStorage.setItem('lang','{lang}')}}catch(e){{}}"
            )
            page = ctx.new_page()
            page.goto(BASE + path, wait_until="networkidle", timeout=180_000)
            page.wait_for_timeout(1600)  # fonts, and the staggered entrance animations
            dest = OUT / f"{name}.png"
            page.screenshot(path=str(dest))
            optimise(dest)
            print(f"  {dest.name:<20} {dest.stat().st_size / 1024:>6.0f} KB  ({lang}/{scheme})")
            ctx.close()
        browser.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"failed: {exc}\nIs `npm run preview` on :4173 and the API on :8000?")
