"""UiState 自检：几何/标签页/分栏比例 保存后能完整恢复。"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from main_window import MainWindow

app = QApplication(sys.argv)
OK = True
state = {"win1": None, "win2": None, "expect": None}


def check(name: str, cond: bool, extra: str = "") -> None:
    global OK
    print(("PASS " if cond else "FAIL ") + name + ((" | " + extra) if extra else ""))
    if not cond:
        OK = False


def phase1() -> None:
    win1 = state["win1"]
    win1.resize(700, 500)
    win1.move(60, 50)
    win1.tabs.setCurrentIndex(1)          # 停在「文件夹」标签
    win1._save_ui_state()
    g = win1.geometry()
    state["expect"] = (g.width(), g.height(), g.x(), g.y())
    print(f"保存: {g.width()}x{g.height()} @ ({g.x()},{g.y()}) tab={win1.tabs.currentIndex()}")
    win2 = MainWindow()                    # 第二个实例应从 ui_state.json 恢复
    win2.show()
    state["win2"] = win2
    QTimer.singleShot(600, phase2)


def phase2() -> None:
    win2 = state["win2"]
    g = win2.geometry()
    w, h, x, y = state["expect"]
    check("窗口大小恢复", (g.width(), g.height()) == (w, h),
          f"{g.width()}x{g.height()} (期望 {w}x{h})")
    check("窗口位置恢复", abs(g.x() - x) <= 6 and abs(g.y() - y) <= 6,
          f"{g.x()},{g.y()} (期望 {x},{y})")
    check("标签页恢复", win2.tabs.currentIndex() == 1,
          f"tab={win2.tabs.currentIndex()}")
    check("分栏比例恢复",
          sum(win2.splitter.sizes()) > 0 and len(win2.splitter.sizes()) == 2,
          str(win2.splitter.sizes()))
    for key in ("win1", "win2"):
        w = state.get(key)
        if w is not None:
            w._really_quit = True
    app.quit()


win1 = MainWindow()
win1.show()
state["win1"] = win1
QTimer.singleShot(1000, phase1)
app.exec()
sys.exit(0 if OK else 1)
