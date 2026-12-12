"""FolderStore 统计自检：计数键（今日/本周/本月/总计）、排序、置顶、去重守卫。"""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from folder_tracker import FolderStore, _dkey, _wkey, _mkey

OK = True


def check(name, cond, extra=""):
    global OK
    print(("PASS " if cond else "FAIL ") + name + ((" | " + extra) if extra else ""))
    if not cond:
        OK = False


def main() -> int:
    tmp = Path(tempfile.gettempdir()) / "folders_selftest.json"
    if tmp.exists():
        tmp.unlink()
    s = FolderStore()
    s.path = tmp
    s.items = []          # 测试用独立数据，不碰真实 folders.json

    s.add(r"C:\demo\proj", "manual")
    s.bump(r"C:\demo\proj", opened=True)
    s.bump(r"C:\demo\proj", opened=False)   # 模拟资源管理器访问
    c = s._find(r"C:\demo\proj")["counts"]
    check("计数键齐全", c.get(_dkey()) == 2 and c.get(_wkey()) == 2
          and c.get(_mkey()) == 2 and c.get("total") == 2, str(c))
    check("最近打开时间已记录", s._find(r"C:\demo\proj").get("last_open", 0) > 0)

    s.add(r"C:\demo\other", "manual")
    s.bump(r"C:\demo\other", opened=True)
    s.set_order_mode("today")
    top = s.items_sorted()[0]
    check("按今日排序", top["path"].endswith("proj"), top["path"])

    s.set_pinned(r"C:\demo\other", True)
    check("置顶优先", s.items_sorted()[0]["path"].endswith("other"))

    s.set_pinned(r"C:\demo\other", False)
    s.add(r"C:\demo\third", "manual")
    s.set_order_mode("manual")
    s.set_order([r"C:\demo\other", r"C:\demo\third", r"C:\demo\proj"])
    check("手动顺序保存（同组顺序）",
          [it["path"] for it in s.items_sorted()] == [r"C:\demo\other", r"C:\demo\third", r"C:\demo\proj"],
          str([it["path"] for it in s.items_sorted()]))

    # 工具刚打开过的路径，90 秒内不重复计数（防双计）
    before = s._find(r"C:\demo\proj")["counts"]["total"]
    s.bump_recent(r"C:\demo\proj")
    after = s._find(r"C:\demo\proj")["counts"]["total"]
    check("防双计守卫", before == after, f"{before}->{after}")

    s.remove(r"C:\demo\proj")
    check("移除生效", s._find(r"C:\demo\proj") is None)
    if tmp.exists():
        tmp.unlink()
    print("FolderStore 自检", "通过 ✅" if OK else "失败 ❌")
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main())
