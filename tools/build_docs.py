"""Build the GitHub Pages demo (docs/) from the real frontend in static/.

The demo is NOT a second copy of the UI: index.html, app.js and styles.css are copied verbatim,
and demo/demo-store.js (an in-browser fake backend) is plugged in before app.js.
Run:  python tools/build_docs.py
"""
from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC, DEMO, DOCS = ROOT / "static", ROOT / "demo", ROOT / "docs"

# GitHub Pages cannot send headers, so the same policy is applied through a <meta> tag.
CSP_META = (
    '<meta http-equiv="Content-Security-Policy" content="default-src \'self\'; script-src \'self\'; '
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
    "img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'\" />"
)


def main() -> None:
    shutil.rmtree(DOCS, ignore_errors=True)
    DOCS.mkdir()
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    html = html.replace('<link rel="stylesheet" href="/styles.css" />', '<link rel="stylesheet" href="styles.css" />')
    html = html.replace('<script src="/app.js"></script>', '<script src="demo-store.js"></script>\n  <script src="app.js"></script>')
    html = html.replace("<head>", f"<head>\n  {CSP_META}", 1)
    assert "demo-store.js" in html and 'href="styles.css"' in html, "static/index.html changed: update build_docs.py"
    (DOCS / "index.html").write_text(html, encoding="utf-8")
    for name in ("app.js", "styles.css"):
        shutil.copy2(STATIC / name, DOCS / name)
    shutil.copy2(DEMO / "demo-store.js", DOCS / "demo-store.js")
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    print("docs/ rebuilt from static/ + demo/demo-store.js")


if __name__ == "__main__":
    main()
