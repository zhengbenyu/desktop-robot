"""一次性引导：扫描「最近使用」并把文件夹访问并入 folders.json。

请在机器人停止时运行：python import_recent_once.py
之后启动机器人即可看到带真实计数的文件夹列表。
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import QApplication

from folder_tracker import FolderStore, RecentWatcher, _dkey


def main() -> int:
    app = QApplication(sys.argv)
    store = FolderStore()
    watcher = RecentWatcher(store)
    seen: list[str] = []

    def collect(paths: list) -> None:
        seen.extend(paths)
        for p in paths:
            store.bump_recent(p)

    watcher.folders_seen.connect(collect)
    watcher.poll(force=True)
    uniq = Counter(p.lower() for p in seen)
    print(f"识别 {len(seen)} 次访问，{len(uniq)} 个不同文件夹")
    items = store.items_sorted()
    print("当前排行（前 8）：")
    for i, it in enumerate(items[:8], 1):
        c = it.get("counts", {})
        print(f"  {i}. {it.get('name')}  今日 {c.get(_dkey(), 0)} / 总计 {c.get('total', 0)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
