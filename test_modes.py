"""对话模式自检：模式切换持久化、autoclaw 桥双向收发、custom 未配置提示。"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from main_window import MainWindow
from mode_store import MODE_NAMES

OK = True


def check(name: str, cond: bool, extra: str = "") -> None:
    global OK
    print(("PASS " if cond else "FAIL ") + name + ((" | " + extra) if extra else ""))
    if not cond:
        OK = False


def main() -> int:
    app = QApplication(sys.argv)
    # 测试前重置为监控模式，保证"默认模式"断言成立
    from mode_store import ModeStore as MS
    MS().set("monitor")
    win = MainWindow()
    win.show()
    pet = win.pet
    outbox = win.bridge.outbox
    inbox = win.bridge.inbox

    check("默认模式为 Python 监控", win.mode_store.mode == "monitor")

    # ---- 切到 custom（未配置 API）----
    win.set_mode("custom")
    check("切换到 自主 AI 模型", win.mode_store.mode == "custom")
    win.input.setText("你好")
    win.send_chat()
    view = win.chat_view.toPlainText()
    check("custom 未配置时给出提示", "尚未配置模型" in view)

    # ---- 切到 autoclaw，发送消息 ----
    win.set_mode("autoclaw")
    check("切换到 AutoClaw 机器人", win.mode_store.mode == "autoclaw")
    win.input.setText("模式自检消息")
    win.send_chat()
    inbox_text = inbox.read_text(encoding="utf-8")
    ok_send = False
    try:
        rec = json.loads(inbox_text.strip().splitlines()[-1])
        ok_send = rec.get("text") == "模式自检消息" and bool(rec.get("context"))
    except Exception:
        pass
    check("消息写入收件箱（含上下文）", ok_send, inbox_text[-80:])

    # ---- 模拟 AutoClaw 回复（含宠物路径）----
    pet.input.setText("宠物问题")
    pet._send()  # autoclaw 模式：应标记 _claw_user 并写入收件箱
    check("宠物消息也走桥", "宠物问题" in inbox.read_text(encoding="utf-8"))
    check("宠物进入等待态", pet._think is True)

    outbox.open("a", encoding="utf-8").write(
        json.dumps({"text": "我是AutoClaw的回复"}, ensure_ascii=False) + "\n")
    outbox.open("a", encoding="utf-8").close()

    def step2() -> None:
        chat_text = pet.chat.toPlainText()
        check("宠物收到 AutoClaw 回复", "AutoClaw的回复" in chat_text,
              f"chat={chat_text[-40:]!r}")
        check("宠物退出等待态", pet._think is False)
        view2 = win.chat_view.toPlainText()
        check("回复同步进主窗口", ("宠物问题" in view2) and ("AutoClaw的回复" in view2))
        # 模式持久化
        from mode_store import ModeStore
        check("模式已持久化", ModeStore().mode == "autoclaw")
        win.mode_store.set("monitor")
        # 清空桥接文件，避免残留消息重复触发 AutoClaw 侧监听
        for f in (inbox, outbox):
            try:
                f.write_text("", encoding="utf-8")
            except OSError:
                pass
        win._really_quit = True
        app.quit()

    QTimer.singleShot(1500, step2)
    app.exec()
    print("模式自检", "通过 ✅" if OK else "失败 ❌")
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main())
