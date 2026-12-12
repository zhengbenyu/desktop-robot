"""针对已修复 Bug 与 UI 布局的专项回归自检。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from claw_bridge import ClawBridge
from main_window import MainWindow

OK = True


def check(name: str, cond: bool, extra: str = "") -> None:
    global OK
    print(("PASS " if cond else "FAIL ") + name + ((" | " + extra) if extra else ""))
    if not cond:
        OK = False


def main() -> int:
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()

    def verify() -> None:
        # 1. 文件夹「最近访问」列读取顶层 last_open
        tmp_dir = tempfile.mkdtemp(prefix="dr_folder_")
        win.folder_store.add(tmp_dir, "manual")
        win.folder_store.bump(tmp_dir, opened=True)
        win._folder_refresh()
        found_last = ""
        for i in range(win.folder_tree.topLevelItemCount()):
            it = win.folder_tree.topLevelItem(i)
            if it.data(0, 0x0100) == tmp_dir:  # Qt.UserRole == 0x0100
                found_last = it.text(5)
                break
        win.folder_store.remove(tmp_dir)
        try:
            os.rmdir(tmp_dir)
        except OSError:
            pass
        check("文件夹最近访问列显示时间", bool(found_last and found_last != "—"), found_last)

        # 1.5. 切换排序模式不崩溃（manual <-> smart）
        idx_manual = win.folder_mode.findData("manual")
        idx_smart = win.folder_mode.findData("smart")
        orig_mode = win.folder_store.order_mode
        try:
            win.folder_mode.setCurrentIndex(idx_manual)
            win.folder_mode.setCurrentIndex(idx_smart)
            check("文件夹切换排序模式正常", True)
        finally:
            win.folder_store.set_order_mode(orig_mode)

        # 2. 大模型历史成对记录（不丢 user）
        win._history.clear()
        win._pending_user_text = "测试问题"
        win._on_llm_done("测试回复")
        check("大模型对话历史成对保存",
              win._history == [("user", "测试问题"), ("assistant", "测试回复")],
              str(win._history))

        # 3. 桌面宠物缩放至 0.35 展开聊天面板时不遮挡机器人，且收起后窗口紧凑
        pet = win.pet
        check("宠物存在", pet is not None)
        if pet is not None:
            pet.set_scale(0.35)
            pet.set_chat_mode(False)
            collapsed_h = pet.height()
            pet._update_feet_from_pos()
            feet_before = pet._feet_y
            pet.set_chat_mode(True)
            pet.repaint()
            expanded_h = pet.height()
            pet._update_feet_from_pos()
            feet_after = pet._feet_y
            panel_geo = pet.panel.geometry()
            robot_rect = pet._robot_rect
            no_overlap = panel_geo.bottom() <= robot_rect.top() + 2
            check("宠物收起窗口紧凑", collapsed_h < expanded_h,
                  f"{collapsed_h} -> {expanded_h}")
            check("宠物缩放0.35展开面板不遮挡本体", no_overlap,
                  f"panel_bottom={panel_geo.bottom()}, robot_top={robot_rect.top():.1f}")
            check("宠物展开收起脚底锚点不变", abs(feet_before - feet_after) <= 4.0,
                  f"{feet_before:.1f} vs {feet_after:.1f}")
            pet.set_chat_mode(False)

        # 4. ClawBridge 文件截断恢复能力
        outbox = win.bridge.outbox
        orig = outbox.read_bytes() if outbox.exists() else b""
        try:
            win.bridge._pos = 99999
            outbox.write_text(json.dumps({"text": "截断恢复测试"}, ensure_ascii=False) + "\n",
                              encoding="utf-8")
            got = []
            win.bridge.reply_arrived.connect(got.append)
            win.bridge._poll()
            check("ClawBridge截断后位置重置并读到回复", got == ["截断恢复测试"], str(got))
        finally:
            outbox.write_bytes(orig)
            win.bridge._pos = len(orig)

        win._really_quit = True
        app.quit()

    QTimer.singleShot(500, verify)
    app.exec()
    print("专项回归自检", "通过 ✅" if OK else "失败 ❌")
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main())
