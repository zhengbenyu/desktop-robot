"""宠物自检：创建/隐藏/进程事件反应/对话回路（轮询等待，时序稳健）。"""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from main_window import MainWindow
from mode_store import ModeStore as MS

OK = True
S = {"win": None, "pet": None, "proc": None, "t": 0.0}


def check(name: str, cond: bool, extra: str = "") -> None:
    global OK
    print(("PASS " if cond else "FAIL ") + name + ((" | " + extra) if extra else ""))
    if not cond:
        OK = False


def main() -> int:
    app = QApplication(sys.argv)
    MS().set("monitor")
    win = MainWindow()
    win.show()
    check("宠物随主窗口创建", win.pet is not None and win.pet.isVisible())
    pet = win.pet

    win.set_pet_visible(False)
    check("隐藏宠物生效", not pet.isVisible() and win.pet_prefs.enabled is False)
    win.set_pet_visible(True)
    check("重新显示宠物", win.pet is not None and win.pet.isVisible()
          and win.pet_prefs.enabled is True)
    pet = win.pet

    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    S["proc"] = proc
    S["t"] = time.time()

    def poll_started() -> None:
        now = time.time()
        hit = any(i.pid == proc.pid for i in win.monitor.snapshot())
        ev = [e for e in win.event_log.recent(30)
              if e.pid == proc.pid and e.kind == "started"]
        if hit and ev:
            check("监控发现演示进程", True)
            check("启动事件已记录", True)
            pet.input.setText("现在有哪些进程？")
            pet._send()
            QTimer.singleShot(400, lambda: check_reply(app))
            return
        if now - S["t"] < 9:
            QTimer.singleShot(300, lambda: poll_started())
            return
        check("监控发现演示进程", False, "9 秒未发现")
        check("启动事件已记录", False)
        finish()

    def check_reply(app) -> None:
        chat_text = pet.chat.toPlainText()
        S["reply_ok"] = "Python 进程" in chat_text
        check("宠物对话有回复", S["reply_ok"], chat_text[-60:])
        text = win.chat_view.toPlainText()
        S["sync_ok"] = "现在有哪些进程？" in text
        check("宠物对话同步到主窗口", S["sync_ok"])
        proc.terminate()
        S["t"] = time.time()
        QTimer.singleShot(300, lambda: poll_exited(app))

    def poll_exited(app) -> None:
        now = time.time()
        exited = [e for e in win.event_log.recent(30)
                  if e.pid == S["proc"].pid and e.kind == "exited"]
        if exited:
            check("退出事件已记录", True,
                  f"（扫描间隔 2 秒，{round(now - S['t'], 1)} 秒内捕获）")
            finish()
            return
        if now - S["t"] < 9:
            QTimer.singleShot(300, lambda: poll_exited(app))
            return
        check("退出事件已记录", False, "9 秒未捕获退出事件")
        finish()

    def finish() -> None:
        try:
            S["proc"].wait(1)
        except Exception:
            try:
                S["proc"].kill()
            except Exception:
                pass
        win._really_quit = True
        app.quit()

    QTimer.singleShot(800, poll_started)
    app.exec()
    return 0 if OK else 1


if __name__ == "__main__":
    status = main()
    print("宠物自检", "通过 ✅" if status == 0 else "失败 ❌")
    sys.exit(status)
