"""离屏渲染 GPT 皮肤，输出截图供核对。"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from main_window import MainWindow
from mode_store import ModeStore as MS

app = QApplication(sys.argv)
MS().set("monitor")
win = MainWindow()
pet = win.pet
pet._set_skin("gpt")
app.processEvents()
print("resolved =", pet._resolved_skin, "frames =", [p.name for p in pet._skin_frames])
pet.grab().save("gpt_render.png")
win._really_quit = True
print("saved gpt_render.png")
