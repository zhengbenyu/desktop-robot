"""按窗口标题/句柄截取窗口画面为 PNG（含 Chromium/Electron 完整内容）。

用法：python capture_window.py <标题关键词> [输出.png]
"""
import ctypes
import os
import sys
from ctypes import wintypes

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_watcher import list_visible_windows  # noqa: E402

u = ctypes.windll.user32
g = ctypes.windll.gdi32


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _BI(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


def capture_hwnd(hwnd: int, out_png: str) -> str:
    import time
    r = _RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    width, height = r.right - r.left, r.bottom - r.top
    if width <= 0 or height <= 0:
        raise ValueError("窗口尺寸无效")
    hdc_win = u.GetWindowDC(hwnd)
    hdc_mem = g.CreateCompatibleDC(hdc_win)
    bmp = g.CreateCompatibleBitmap(hdc_win, width, height)
    g.SelectObject(hdc_mem, bmp)
    u.PrintWindow(hwnd, hdc_mem, 2)   # 2 = PW_RENDERFULLCONTENT（支持 Chromium）
    bi = _BI()
    bi.biSize = ctypes.sizeof(bi)
    bi.biWidth, bi.biHeight = width, -height
    bi.biPlanes, bi.biBitCount = 1, 32
    buf = ctypes.create_string_buffer(width * height * 4)
    g.GetDIBits(hdc_mem, bmp, 0, height, buf, ctypes.byref(bi), 0)
    img = Image.frombuffer("RGB", (width, height), buf.raw, "raw", "BGRX")
    g.DeleteObject(bmp)
    g.DeleteDC(hdc_mem)
    u.ReleaseDC(hwnd, hdc_win)
    img.save(out_png)
    # Chromium/Electron 应用 PrintWindow 可能得到黑帧：
    # 检测亮度，几乎全黑则回退为屏幕区域截取（窗口需在前台可见）
    gray = img.convert("L")
    hist = gray.histogram()
    dark = sum(hist[:16])
    if dark / (width * height) > 0.95:
        from PIL import ImageGrab
        time.sleep(1.2)
        shot = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom))
        shot.save(out_png)
    return out_png


def main() -> int:
    kw = sys.argv[1] if len(sys.argv) > 1 else "chatgpt"
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "assets", "capture", "window.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cand = [w for w in list_visible_windows() if kw.lower() in w["title"].lower()]
    if not cand:
        print("NO_WINDOW")
        return 1
    hwnd = cand[0]["hwnd"]
    capture_hwnd(hwnd, out)
    print("CAPTURED", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
