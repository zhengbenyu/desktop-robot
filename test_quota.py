"""AI 额度监控与岛仔风格 UI 自检。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from main_window import MainWindow
from quota_monitor import QuotaStore, read_codex_quota

OK = True


def check(name: str, cond: bool, extra: str = "") -> None:
    global OK
    print(("PASS " if cond else "FAIL ") + name + ((" | " + extra) if extra else ""))
    if not cond:
        OK = False


def main() -> int:
    app = QApplication(sys.argv)

    # 1. 构造独立临时 Codex 会话文件，测试只读解析
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        sess = root / "sessions" / "2026" / "12" / "16"
        sess.mkdir(parents=True)
        rollout = sess / "rollout-demo.jsonl"
        sample = {
            "timestamp": "2026-12-16T12:40:00.000Z",
            "type": "event_msg",
            "payload": {
                "type": "token_count",
                "rate_limits": {
                    "limit_id": "codex",
                    "plan_type": "prolite",
                    "primary": {"used_percent": 42.0, "window_minutes": 10080, "resets_at": time.time() + 7200},
                },
            },
        }
        rollout.write_text(json.dumps(sample) + "\n", encoding="utf-8")
        cq = read_codex_quota(root)
        check("Codex本地只读解析成功", cq.available and cq.primary is not None, cq.status_text)
        check("Codex剩余百分比正确", cq.primary is not None and abs(cq.primary.remaining_percent - 58.0) < 0.1,
              f"{cq.primary.remaining_percent if cq.primary else None}")

        # 2. QuotaStore 持久化与反重力手动校准
        qfile = root / "quota.json"
        st = QuotaStore(path=qfile, codex_dir=root)
        st.refresh()
        st.set_antigravity_manual(used_percent=25.0, reset_hours=4.0, plan="Google AI Pro")
        st2 = QuotaStore(path=qfile, codex_dir=root)
        st2.refresh()
        check("反重力手动校准持久化",
              st2.antigravity.available and st2.antigravity.primary is not None
              and abs(st2.antigravity.primary.remaining_percent - 75.0) < 0.1,
              str(st2.antigravity.primary))

    # 3. 主窗口岛仔侧边栏 + AI 额度页 + 对话口令 + 宠物圆环重绘
    win = MainWindow()
    win.show()

    def verify_ui() -> None:
        check("岛仔侧边导航栏存在", hasattr(win, "nav_list") and win.nav_list.count() >= 6)
        check("AI额度标签页存在", hasattr(win, "quota_page") and win.tabs.count() == 4)
        win.tabs.setCurrentIndex(3)
        win.repaint()
        if win.pet is not None:
            win.pet.repaint()
        reply = win.local_intent("查看 AI 额度")
        check("对话口令可查询AI额度", bool(reply and "Codex" in reply and "反重力" in reply),
              (reply or "")[:80])
        win._really_quit = True
        app.quit()

    QTimer.singleShot(400, verify_ui)
    app.exec()
    print("AI额度与岛仔UI自检", "通过 ✅" if OK else "失败 ❌")
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main())
