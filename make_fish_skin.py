"""把大肥鱼表情 GIF 批量转成透明背景逐帧 PNG 序列，供宠物皮肤轮播。

用法：python make_fish_skin.py [--force]
处理 assets/fish/gif/*.gif（全套 100 张）：
  - assets/fish/<编号>/00.png, 01.png, ...  透明化逐帧（缩放到 256px）
  - assets/fish/<编号>/durations.json        每帧时长(ms)
默认跳过已转换的编号；--force 全部重做。
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

BASE = Path(__file__).resolve().parent
SRC_DIR = BASE / "assets" / "fish" / "gif"
OUT_BASE = BASE / "assets" / "fish"
SENTINEL = (255, 0, 255, 255)
TARGET = 256


def process(path: Path) -> str:
    out_dir = OUT_BASE / path.stem
    dj = out_dir / "durations.json"
    if dj.exists() and any(out_dir.glob("*.png")):
        return f"SKIP {path.name}"
    im = Image.open(path)
    n = getattr(im, "n_frames", 1)
    frames: list[Image.Image] = []
    durations: list[int] = []
    sentinel_arr = np.array(SENTINEL, dtype=np.uint8)
    for i in range(n):
        im.seek(i)
        rgba = im.convert("RGBA")
        for corner in ((0, 0), (rgba.width - 1, 0),
                       (0, rgba.height - 1), (rgba.width - 1, rgba.height - 1)):
            try:
                ImageDraw.floodfill(rgba, corner, SENTINEL, thresh=48)
            except Exception:
                pass
        arr = np.asarray(rgba).copy()
        mask = (arr == sentinel_arr).all(axis=2)
        arr[mask] = 0
        rgba = Image.fromarray(arr, "RGBA")
        if rgba.width > TARGET:
            rgba = rgba.resize((TARGET, TARGET), Image.LANCZOS)
        frames.append(rgba)
        durations.append(int(im.info.get("duration", 100)))

    out_dir.mkdir(parents=True, exist_ok=True)
    for i, f in enumerate(frames):
        f.save(out_dir / f"{i:02d}.png")
    (out_dir / "durations.json").write_text(
        json.dumps({"durations": durations}), encoding="utf-8")
    return f"OK {path.name} -> {out_dir.name}/ {len(frames)} frames"


def main() -> int:
    force = "--force" in sys.argv
    gifs = sorted(SRC_DIR.glob("*.gif"))
    if not gifs:
        print("NO_GIF")
        return 1
    done = skip = 0
    with ProcessPoolExecutor(max_workers=4) as ex:
        for res in ex.map(process, gifs):
            if force or not res.startswith("SKIP"):
                print(res, flush=True)
            if res.startswith("OK"):
                done += 1
            elif res.startswith("SKIP"):
                skip += 1
    print(f"DONE 转换 {done} 跳过 {skip}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
