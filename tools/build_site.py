#!/usr/bin/env python3
"""Build the GitHub Pages site in docs/: copy the images and make the live demo from the real dashboard.

Run after changing the dashboard or the images:  python3 tools/build_site.py
"""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
ASSETS = ["logo-mark.svg", "logo-icon.svg", "logo-wordmark-dark.svg", "logo-wordmark-light.svg",
          "dashboard.png", "social-preview.png", "how-it-works-dark.svg", "how-it-works-light.svg"]

BADGE = """
<a class="demo-pill" href="../">
  <b>Live demo</b> · made-up chats, nothing touches your computer · <u>Back to agent-sync</u>
</a>
<style>
  .demo-pill { position: fixed; left: 16px; bottom: 16px; z-index: 50; padding: 8px 14px; border-radius: 999px;
    font: 12.5px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #ecebe6; text-decoration: none;
    background: rgba(32,32,30,.92); border: 1px solid rgba(240,122,46,.55); box-shadow: 0 6px 24px rgba(0,0,0,.45); }
  .demo-pill b { color: #f07a2e; font-weight: 600; } .demo-pill u { text-decoration-color: rgba(236,235,230,.4); }
</style>
"""


def main() -> None:
    (DOCS / "assets" / "icons").mkdir(parents=True, exist_ok=True)
    for name in ASSETS:
        shutil.copy2(ROOT / "assets" / name, DOCS / "assets" / name)
    for icon in (ROOT / "assets" / "icons").glob("*.svg"):
        shutil.copy2(icon, DOCS / "assets" / "icons" / icon.name)

    html = (ROOT / "lib" / "dashboard" / "index.html").read_text(encoding="utf-8")
    html = html.replace("__TOKEN__", "demo").replace("__APP_NAME__", "agent-sync")
    html = html.replace('href="/logo.svg"', 'href="../assets/logo-mark.svg"')
    html = html.replace("<title>agent-sync · Codex ⇄ Claude Code</title>",
                        "<title>agent-sync · live demo</title>\n"
                        '<meta name="robots" content="noindex">')
    backend = (ROOT / "tools" / "demo-backend.js").read_text(encoding="utf-8")
    html = html.replace("<script>", f"<script>\n{backend}\n</script>\n<script>", 1)
    html = html.replace("</body>", BADGE + "</body>", 1)
    (DOCS / "demo").mkdir(exist_ok=True)
    (DOCS / "demo" / "index.html").write_text(html, encoding="utf-8")
    print("built docs/assets and docs/demo/index.html")


if __name__ == "__main__":
    main()
