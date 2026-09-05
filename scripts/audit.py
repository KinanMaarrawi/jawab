"""Accessibility and weight audit. Runs axe-core against every page, both languages, both schemes.

    .venv/bin/python scripts/audit.py            # a11y only
    .venv/bin/python scripts/audit.py --weight   # also report transferred bytes per page

Requires the Vite dev server on :5173 and the API on :8000. Exits non-zero on any violation, so
it can gate a commit.
"""

import argparse
import sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

DEV_BASE = "http://localhost:5173"
# 127.0.0.1, not localhost: `vite preview` binds IPv6 loopback only, and localhost resolves
# to IPv4 first, so the connection is refused.
DIST_BASE = "http://127.0.0.1:4173"  # the built bundle, not dev modules
AXE_CDN = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"
AXE_LOCAL = Path(__file__).resolve().parent.parent / "data" / "cache" / "axe.min.js"

PAGES = {
    "ask": "/",
    "answer": "/answer?q=" + quote("patience during hardship"),
    "trail": "/trail/13:28",
    "themes": "/themes",
    "theme-detail": "/themes/0",
    "not-found": "/no/such/page",
}


def axe_source() -> str:
    if not AXE_LOCAL.exists():
        AXE_LOCAL.parent.mkdir(parents=True, exist_ok=True)
        AXE_LOCAL.write_bytes(urlopen(AXE_CDN, timeout=60).read())
    return AXE_LOCAL.read_text()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weight", action="store_true", help="also report bytes transferred")
    ap.add_argument(
        "--dist",
        action="store_true",
        help="audit the production build on :4173 (npm run preview) rather than the dev server",
    )
    ap.add_argument("--langs", default="ar,en")
    ap.add_argument("--themes", default="light,dark")
    args = ap.parse_args()

    base = DIST_BASE if args.dist else DEV_BASE
    axe = axe_source()
    failures: list[str] = []
    weights: dict[str, int] = {}

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for lang in args.langs.split(","):
            for scheme in args.themes.split(","):
                ctx = browser.new_context(viewport={"width": 1280, "height": 900})
                ctx.add_init_script(
                    f"try{{localStorage.setItem('theme','{scheme}');"
                    f"localStorage.setItem('lang','{lang}')}}catch(e){{}}"
                )
                page = ctx.new_page()
                seen: dict[str, int] = {}

                def record(response, sink: dict[str, int] = seen) -> None:
                    sink[response.url] = int(response.headers.get("content-length", 0) or 0)

                page.on("response", record)
                for name, path in PAGES.items():
                    page.goto(base + path, wait_until="networkidle", timeout=120_000)
                    page.wait_for_timeout(900)
                    page.evaluate(axe)
                    result = page.evaluate(
                        "async () => await axe.run(document, {resultTypes:['violations']})"
                    )
                    for v in result["violations"]:
                        if v["impact"] in ("serious", "critical", "moderate"):
                            nodes = "; ".join(n["target"][0] for n in v["nodes"][:3])
                            failures.append(
                                f"{name} [{lang}/{scheme}] {v['impact']}: {v['id']} — "
                                f"{v['help']} ({nodes})"
                            )
                    if args.weight and lang == "ar" and scheme == "light":
                        weights[name] = sum(seen.values())
                        seen.clear()
                ctx.close()
        browser.close()

    if weights:
        print("Transferred bytes per page (ar/light, uncached):")
        for name, total in weights.items():
            print(f"  {name:<14} {total / 1024:.0f} KB")
        print()

    if failures:
        print(f"{len(failures)} accessibility violation(s):")
        for f in dict.fromkeys(failures):
            print("  " + f)
        sys.exit(1)
    print("axe-core: no serious, critical or moderate violations.")


if __name__ == "__main__":
    main()
