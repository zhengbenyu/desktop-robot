"""本地意图自检：对话选表情（固定/禁用/情绪词）与模式切换。"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from main_window import MainWindow
from mode_store import ModeStore as MS

OK = True


def check(name: str, cond: bool, extra: str = "") -> None:
    global OK
    print(("PASS " if cond else "FAIL ") + name + ((" | " + extra) if extra else ""))
    if not cond:
        OK = False


def main() -> int:
    app = QApplication(sys.argv)
    MS().set("monitor")   # 测试前置：重置为监控模式
    win = MainWindow()
    win.show()
    pet = win.pet
    result = {"dir": ""}

    def step1() -> None:
        win.input.setText("我要42号表情")
        win.send_chat()
        result["dir"] = pet._skin_frames[0].parent.name if pet._skin_frames else ""
        check("42号表情可对话固定", result["dir"] == "042" and pet._fixed_sticker,
              f"dir={result['dir']}")
        win.input.setText("把10号表情给我换上")
        win.send_chat()
        QTimer.singleShot(200, step2)

    def step2() -> None:
        result["dir"] = pet._skin_frames[0].parent.name if pet._skin_frames else ""
        check("禁用编号被拒绝", result["dir"] == "042" and "禁用" in win.chat_view.toPlainText(),
              f"dir={result['dir']}")
        win.input.setText("来个哭脸表情")
        win.send_chat()
        QTimer.singleShot(200, step3)

    def step3() -> None:
        sad = {4, 36, 37, 38, 43, 66, 69, 85}
        cur = pet._skin_frames[0].parent.name if pet._skin_frames else ""
        check("哭脸表情可对话切换", int(cur) in sad, f"dir={cur}")
        win.input.setText("随便换")
        win.send_chat()
        win.input.setText("切换到autoclaw模式")
        win.send_chat()
        QTimer.singleShot(200, step4)

    def step4() -> None:
        check("对话切换模式", win.mode_store.mode == "autoclaw")
        check("固定已解除", pet._fixed_sticker is False)
        win.mode_store.set("monitor")
        win._really_quit = True
        app.quit()

    QTimer.singleShot(1200, step1)
    app.exec()
    print("意图自检", "通过 ✅" if OK else "失败 ❌")
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main())
