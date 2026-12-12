"""生成大肥鱼表情包图鉴 HTML（本地浏览，网格展示全部动图）。

用法：python gen_gallery.py
输出：assets/fish/表情包图鉴.html
"""
from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
GIF_DIR = BASE / "assets" / "fish" / "gif"
OUT = BASE / "assets" / "fish" / "表情包图鉴.html"

DISABLED: set[int] = set()
_dj = BASE / "assets" / "fish" / "disabled.json"
if _dj.exists():
    try:
        DISABLED = {int(x) for x in json.loads(
            _dj.read_text(encoding="utf-8-sig")).get("disabled", [])}
    except Exception:
        DISABLED = set()


def main() -> int:
    gifs = sorted(GIF_DIR.glob("*.gif"), key=lambda g: int(g.stem) if g.stem.isdigit() else 0)
    if not gifs:
        print("NO_GIF")
        return 1
    cards = "\n".join(
        f'<a class="card{" disabled" if int(g.stem) in DISABLED else ""}" '
        f'href="gif/{g.name}" target="_blank">'
        f'<img loading="lazy" src="gif/{g.name}" alt="{g.stem}">'
        f'<div class="num">№ {int(g.stem)}{"（已禁用）" if int(g.stem) in DISABLED else ""}</div></a>'
        for g in gifs)
    html = f"""<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8">
<title>大肥鱼表情包图鉴 · {len(gifs)} 张</title>
<style>
body{{background:#14171c;color:#dfe5ee;font-family:"Microsoft YaHei",sans-serif;
 margin:0;padding:24px;}}
h1{{font-size:20px;margin:0 0 6px;}}
p.tip{{color:#8a93a6;font-size:13px;margin:0 0 18px;}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:14px;}}
.card{{display:block;background:#1e232b;border:1px solid #2a3140;border-radius:12px;
 overflow:hidden;text-decoration:none;transition:transform .15s,border-color .15s;}}
.card:hover{{transform:scale(1.04);border-color:#4F8CFF;}}
.card.disabled{{opacity:.35;filter:grayscale(1);}}
.card img{{width:100%;display:block;background:#0f1216;}}
.num{{text-align:center;padding:6px 0;color:#8ab4ff;font-size:13px;font-weight:bold;}}
</style></head><body>
<h1>🐟 大肥鱼表情包图鉴 · {len(gifs)} 张</h1>
<p class="tip">点卡片可看大图。灰色带"已禁用"的不会出现在轮换里；想固定某个表情：在 AutoClaw 对话里说"我要 № 42 号表情"即可。</p>
<div class="grid">
{cards}
</div></body></html>"""
    OUT.write_text(html, encoding="utf-8")
    print(f"GALLERY_OK {len(gifs)}")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
