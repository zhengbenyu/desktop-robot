"""无界面自检：监控、事件、离线应答、配置读写全链路验证。"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

# 兼容启用 safe_path 的 Python：把脚本目录加入模块搜索路径
sys.path.insert(0, str(Path(__file__).resolve().parent))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import psutil

from chat_engine import EchoEngine, build_context_block
from config import AppConfig
from event_log import EventLog
from monitor import ProcessMonitor

from PySide6.QtCore import QCoreApplication, QTimer

OK = True


def check(name: str, cond: bool, extra: str = "") -> None:
    global OK
    print(("PASS " if cond else "FAIL ") + name + ((" | " + extra) if extra else ""))
    if not cond:
        OK = False


def main() -> int:
    app = QCoreApplication(sys.argv)

    # ---- 启动 3 个测试用 python 子进程 ----
    this_py = sys.executable
    procs = [
        subprocess.Popen([this_py, "-c", "import time; time.sleep(30)"]) for _ in range(3)
    ]
    time.sleep(0.8)

    mon = ProcessMonitor(interval=0.5)
    log = EventLog(maxlen=100)
    engine = EchoEngine()

    result = {"snapshot": [], "started": 0, "exited": set()}

    def on_snap(items):
        result["snapshot"] = items

    def on_started(p):
        result["started"] += 1
        log.add("started", p.name, p.pid, p.cmdline)

    def on_exited(p):
        result["exited"].add(p.pid)
        log.add("exited", p.name, p.pid, p.cmdline)

    mon.snapshot_ready.connect(on_snap)
    mon.process_started.connect(on_started)
    mon.process_exited.connect(on_exited)
    mon.start()

    def phase2():
        # 此刻应有 >=3 个 python 进程（含本进程）
        check("监控发现测试进程", len(result["snapshot"]) >= 3,
              f"发现 {len(result['snapshot'])} 个")
        pids = {p.pid for p in result["snapshot"]}
        check("测试进程 PID 均被识别", all(p.pid in pids for p in procs))
        check("事件日志有启动记录", len(log.recent(50)) >= 3, f"{len(log.recent(50))} 条")
        result["baseline"] = len(result["snapshot"])

        # ---- 离线应答 ----
        snap = mon.snapshot()
        r1 = engine.reply("现在有哪些进程？", snap, log.recent_text())
        check("离线应答-列表", str(procs[0].pid) in r1 or "没有" not in r1[:20])
        r2 = engine.reply("谁最占CPU", snap, log.recent_text())
        check("离线应答-CPU", "pid=" in r2)
        ctx = build_context_block(snap, log.recent_text())
        check("上下文构建", "当前共有" in ctx and "近期进程事件" in ctx)

        # ---- 配置读写 ----
        cfg = AppConfig()
        cfg.monitor_interval = 1.5
        cfg.save()
        cfg2 = AppConfig.load()
        check("配置读写", abs(cfg2.monitor_interval - 1.5) < 1e-6)

        # ---- 结束测试进程，验证退出事件 ----
        for p in procs:
            p.terminate()
        QTimer.singleShot(2500, phase3)

    def phase3():
        test_pids = {p.pid for p in procs}
        check("捕获测试进程退出事件", test_pids <= result["exited"])
        remaining_pids = {p.pid for p in result["snapshot"]}
        check("快照同步移除",
              test_pids.isdisjoint(remaining_pids),
              f"{result['baseline']} -> {len(result['snapshot'])}")
        for p in procs:
            try:
                p.wait(2)
            except Exception:
                try:
                    psutil.Process(p.pid).kill()
                except Exception:
                    pass
        print("\n== 自检结果:", "全部通过 ✅" if OK else "存在失败项 ❌", "==")
        app.exit(0 if OK else 1)

    QTimer.singleShot(2000, phase2)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
