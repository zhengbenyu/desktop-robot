"""UI 冒烟自检：离屏构建主窗口，验证界面与聊天回路。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    ok = {"chat": False}

    def step1() -> None:
        win.input.setText("现在有哪些进程？")
        win.send_chat()
        QTimer.singleShot(300, step2)

    def step2() -> None:
        text = win.chat_view.toPlainText()
        if ("Python 进程" in text) and ("pid=" in text or "没有检测到" in text):
            ok["chat"] = True
            print("PASS UI 聊天回路")
        else:
            print("FAIL UI 聊天回路 | 实际输出：" + text[:200])
        win._really_quit = True
        app.quit()

    QTimer.singleShot(1500, step1)
    app.exec()
    print("UI 冒烟", "通过 ✅" if ok["chat"] else "失败 ❌")
    return 0 if ok["chat"] else 1


if __name__ == "__main__":
    sys.exit(main())
