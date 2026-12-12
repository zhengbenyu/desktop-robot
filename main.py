"""PyDeskRobot 入口：python main.py

可选参数：
  --interval N     进程扫描间隔秒数（覆盖配置文件）
  --offscreen      无界面模式（自动化测试用，窗口不显示）
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# 兼容启用 safe_path 的 Python：把脚本目录加入模块搜索路径
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import QApplication

from config import AppConfig, APP_NAME
from main_window import MainWindow


def main() -> int:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--interval", type=float, default=None,
                        help="进程扫描间隔（秒），覆盖配置文件")
    parser.add_argument("--offscreen", action="store_true",
                        help="无界面模式（自动化测试用）")
    args = parser.parse_args()

    if args.offscreen:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)

    if args.interval is not None:
        cfg = AppConfig.load()
        cfg.monitor_interval = max(0.5, args.interval)
        cfg.save()

    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
