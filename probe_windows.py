"""枚举当前所有可见顶层窗口（进程 + 标题），用于排查窗口识别问题。

运行：python probe_windows.py [过滤词]
带过滤词时只显示进程名或标题包含该词的窗口。
"""
import os
import sys
from pathlib import Path

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from window_watcher import list_visible_windows


def main() -> int:
    app = QApplication(sys.argv)
    flt = sys.argv[1].lower() if len(sys.argv) > 1 else ""
    wins = list_visible_windows()
    print("可见顶层窗口总数:", len(wins))
    seen = set()
    shown = 0
    for w in wins:
        try:
            pname = psutil.Process(w["pid"]).name()
        except Exception:
            pname = "?"
        key = (pname, w["title"])
        if key in seen:
            continue
        seen.add(key)
        if flt and flt not in pname.lower() and flt not in w["title"].lower():
            continue
        shown += 1
        print(f"[{pname}] {w['title'][:80]}")
    print("显示:", shown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
