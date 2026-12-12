"""从 ChatGPT 窗口截图中提取蓝色机器人形象 → 透明皮肤帧（v3：自动定位）。

v3：不再用人工估算的裁剪框（曾把脚切掉、比例失真），改为在搜索区域内
用“蓝色主导像素”掩码 + 最大连通块自动求机器人真实边界，再裁剪 / 去背 /
边框带去干扰 / 输出。
"""
from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

from PIL import Image, ImageDraw
import numpy as np

BASE = Path(__file__).resolve().parent
SRC = BASE / "assets" / "capture" / "fullscreen.png"
REGION = (240, 1150, 520, 1450)       # 搜索区域（宽松，含完整机器人）
MARGIN = 4                            # 裁剪外扩像素
FRAME = 12                            # 边框干扰清理带宽度
SENTINEL = (255, 0, 255, 255)
OUT_DIR = BASE / "assets" / "gpt_bot"


def union_of_big_components(mask: np.ndarray, min_px: int = 150) -> np.ndarray:
    """返回 mask 中所有 ≥ min_px 的 4-连通块的并集。"""
    h, w = mask.shape
    labels = np.zeros((h, w), dtype=np.int32)
    sizes: dict[int, int] = {}
    cur = 0
    for sy in range(h):
        for sx in range(w):
            if mask[sy, sx] and labels[sy, sx] == 0:
                cur += 1
                labels[sy, sx] = cur
                q = deque([(sy, sx)])
                n = 0
                while q:
                    cy, cx = q.popleft()
                    n += 1
                    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] \
                                and labels[ny, nx] == 0:
                            labels[ny, nx] = cur
                            q.append((ny, nx))
                sizes[cur] = n
    keep_ids = [k for k, v in sizes.items() if v >= min_px]
    out = np.isin(labels, keep_ids) if keep_ids else np.zeros_like(mask)
    print(f"components: {sorted(sizes.values(), reverse=True)[:8]} "
          f"kept(≥{min_px}px): {sorted((sizes[k] for k in keep_ids), reverse=True)}")
    return out


def largest_component_mask(mask: np.ndarray) -> np.ndarray:
    """返回 mask 中最大 4-连通块的布尔掩码。"""
    h, w = mask.shape
    labels = np.zeros((h, w), dtype=np.int32)
    sizes: dict[int, int] = {}
    cur = 0
    for sy in range(h):
        for sx in range(w):
            if mask[sy, sx] and labels[sy, sx] == 0:
                cur += 1
                labels[sy, sx] = cur
                q = deque([(sy, sx)])
                n = 0
                while q:
                    cy, cx = q.popleft()
                    n += 1
                    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] \
                                and labels[ny, nx] == 0:
                            labels[ny, nx] = cur
                            q.append((ny, nx))
                sizes[cur] = n
    out = np.zeros_like(mask)
    if sizes:
        keep = max(sizes, key=lambda k: sizes[k])
        out = labels == keep
    print("mask components:", sorted(sizes.values(), reverse=True)[:8])
    return out


def largest_opaque_only(arr: np.ndarray) -> np.ndarray:
    """仅保留 alpha>0 的最大 4-连通块，其余置全透明。"""
    alpha = arr[..., 3] > 0
    keep = largest_component_mask(alpha)
    arr[~keep] = 0
    return arr


def main() -> int:
    if not SRC.exists():
        print("NO_SOURCE", SRC)
        return 1
    img = Image.open(SRC).convert("RGB")
    rx0, ry0, rx1, ry1 = REGION
    reg = np.asarray(img.crop(REGION)).astype(int)
    r, g, b = reg[..., 0], reg[..., 1], reg[..., 2]

    # 1) 蓝色主导掩码 → 所有大块取并集 → 机器人真实边界
    #    （头瓣间的深色折痕会把蓝色区域断开，单取最大块会切掉脚/头瓣）
    blue = (b > r + 20) & (b > 80)
    body = union_of_big_components(blue, min_px=150)
    ys, xs = np.nonzero(body)
    if len(xs) == 0:
        print("NO_ROBOT")
        return 1
    bx0, bx1 = int(xs.min()), int(xs.max())
    by0, by1 = int(ys.min()), int(ys.max())
    print(f"robot bbox in region: x {bx0}..{bx1} y {by0}..{by1} "
          f"size {bx1 - bx0 + 1}x{by1 - by0 + 1} "
          f"aspect={(bx1 - bx0 + 1) / (by1 - by0 + 1):.3f}")
    print(f"robot bbox in fullscreen: x {rx0 + bx0}..{rx0 + bx1} "
          f"y {ry0 + by0}..{ry0 + by1}")

    # 2) 按真实边界 + 外扩裁剪
    cx0 = max(0, bx0 - MARGIN)
    cy0 = max(0, by0 - MARGIN)
    cx1 = min(reg.shape[1], bx1 + MARGIN + 1)
    # 底边不外扩：脚底以下只有文字顶部（次像素抗锯齿带蓝边，
    # 逃过中性色判定且与脚轮廓连通），必须排除
    cy1 = min(reg.shape[0], by1 + 2)
    crop = img.crop((rx0 + cx0, ry0 + cy0, rx0 + cx1, ry0 + cy1)).convert("RGBA")

    # 3) 四角洪泛去背景
    for corner in ((0, 0), (crop.width - 1, 0), (0, crop.height - 1),
                   (crop.width - 1, crop.height - 1)):
        ImageDraw.floodfill(crop, corner, SENTINEL, thresh=42)
    arr = np.asarray(crop).copy()
    arr[(arr == np.array(SENTINEL, dtype=np.uint8)).all(axis=2)] = 0

    # 4) 边框带去干扰：贴边的文字残片 / 白色 UI 条都是中性色，机器人是蓝系；
    #    胸口 “>-” 与眼睛在深部，不受影响
    rr, gg, bb = arr[..., 0].astype(int), arr[..., 1].astype(int), arr[..., 2].astype(int)
    alpha = arr[..., 3] > 0
    neutral = (np.abs(rr - gg) < 20) & (np.abs(gg - bb) < 20) & (np.abs(rr - bb) < 20)
    hh, ww = arr.shape[:2]
    yy = np.arange(hh)[:, None]
    xx = np.arange(ww)[None, :]
    # 左/右/顶边框 12px；底边 30px（脚底附近有贴着的灰色文字，脚是蓝系不受影响）
    frame = ((xx < FRAME) | (xx >= ww - FRAME) | (yy < FRAME) | (yy >= hh - 30))
    kill = alpha & neutral & frame
    arr[kill] = 0
    print("frame neutral removed_px =", int(kill.sum()))

    # 5) 连通域清理：只留机器人本体
    arr = largest_opaque_only(arr)

    cut = Image.fromarray(arr, "RGBA")
    bbox = cut.getbbox()
    if bbox:
        cut = cut.crop(bbox)
    cut = cut.resize((205, int(cut.height * 205 / cut.width)), Image.NEAREST)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cut.save(OUT_DIR / "00.png")

    # 中灰底 3x 检查图
    bgv = Image.new("RGBA", (cut.width * 3, cut.height * 3), (120, 124, 134, 255))
    bgv.alpha_composite(cut.resize((cut.width * 3, cut.height * 3), Image.NEAREST))
    bgv.convert("RGB").save(BASE / "assets" / "capture" / "gpt_v3_check.png")
    print("OK", cut.size, "aspect=", round(cut.width / cut.height, 3),
          "->", OUT_DIR / "00.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
