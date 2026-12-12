"""演示：监控中文文件名的 Python 进程。

自动启动两个中文文件名的演示脚本，打印监控器看到的
完整命令行（含中文路径与文件名），随后自动清理。
运行：python demo_chinese_track.py
"""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from monitor import ProcessMonitor

CREATE_NO_WINDOW = 0x08000000


def main() -> int:
    app = QApplication(sys.argv)
    tmp = Path(os.environ.get("TEMP", ".")) / "大肥鱼中文演示"
    tmp.mkdir(exist_ok=True)

    # 1) 写两个中文文件名的演示脚本
    names = ["季度报表_汇总.py", "自动抓取- failing.py".replace(" - failing", "失败重试")]
    scripts = []
    for name in names:
        p = tmp / name
        p.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
        scripts.append(p)

    # 2) 启动它们（CREATE_NO_WINDOW 避免黑框闪烁）
    procs = [subprocess.Popen([sys.executable, str(p)],
                              creationflags=CREATE_NO_WINDOW) for p in scripts]
    time.sleep(0.6)

    # 3) 用机器人同款监控器扫描
    mon = ProcessMonitor(interval=0.5)
    mon.refresh()
    infos = mon.snapshot()

    print("=== 监控器看到的所有 Python 进程命令行 ===")
    ok = True
    for info in infos:
        mark = "  <-- 中文演示进程" if info.pid in {p.pid for p in procs} else ""
        print(f"PID {info.pid:>6}  {info.cmdline}{mark}")

    print("\n=== 中文断言 ===")
    for p, src in zip(procs, names):
        hit = next((i for i in infos if i.pid == p.pid), None)
        good = hit is not None and src in hit.cmdline
        print(("PASS " if good else "FAIL ") + f"{src} -> 命令行: {hit.cmdline if hit else '未找到'}")
        ok = ok and good

    # 4) 清理
    for pr in procs:
        pr.terminate()
    for p in scripts:
        try:
            p.unlink()
        except OSError:
            pass
    tmp.rmdir()
    mon.stop()
    print("\n中文文件名监控", "通过 ✅" if ok else "失败 ❌")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
