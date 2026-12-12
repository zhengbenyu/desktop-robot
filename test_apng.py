"""验证 QMovie 播放透明 APNG：启动后 1.5 秒内应收到多次 frameChanged。"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QMovie

app = QApplication(sys.argv)
m = QMovie(str(Path(__file__).parent / "assets" / "fish" / "001.png"))
m.jumpToFrame(0)
count = {"frames": 0}


def on_frame(_i: int) -> None:
    count["frames"] += 1


m.frameChanged.connect(on_frame)
m.start()

result = {"done": False}


def check() -> None:
    result["done"] = True
    print("1.5 秒内帧变化次数:", count["frames"])
    ok = count["frames"] >= 2
    print("APNG 动画", "通过 ✅" if ok else "失败 ❌")
    app.exit(0 if ok else 1)


QTimer.singleShot(1500, check)
sys.exit(app.exec())
