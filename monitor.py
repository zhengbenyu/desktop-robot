"""进程监控模块：基于 psutil 定时快照本机 Python 进程，并产生启动/退出事件。"""
from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

import psutil
from PySide6.QtCore import QObject, QTimer, Signal


@dataclass
class ProcInfo:
    """一个 Python 进程的快照信息。"""

    pid: int
    ppid: int
    name: str
    exe: str
    cmdline: str
    cpu_percent: float
    memory_mb: float
    create_time: float
    status: str
    script: str = ""   # 脚本短名（如 工作日志、-m 模块名；无脚本为空）

    @property
    def age_seconds(self) -> float:
        return max(0.0, time.time() - self.create_time)

    @property
    def age_text(self) -> str:
        s = int(self.age_seconds)
        if s < 60:
            return f"{s} 秒"
        m, sec = divmod(s, 60)
        if m < 60:
            return f"{m} 分 {sec} 秒"
        h, m = divmod(m, 60)
        return f"{h} 时 {m} 分"


def _join_cmdline(cmd: Optional[List[str]]) -> str:
    if not cmd:
        return ""
    try:
        return subprocess.list2cmdline(cmd)
    except Exception:
        return " ".join(cmd)


def _script_name(cmd: Optional[List[str]]) -> str:
    """从命令行参数提取脚本短名（中文文件名原样保留；无脚本返回空）。"""
    if not cmd or len(cmd) < 2:
        return ""
    rest = cmd[1:]
    for part in rest:
        if part.lower().endswith(".py"):
            return os.path.splitext(os.path.basename(part))[0]
    if "-m" in rest:
        i = rest.index("-m")
        if i + 1 < len(rest):
            return "-m " + rest[i + 1]
    if "-c" in rest:
        return "-c 脚本"
    return ""


class ProcessMonitor(QObject):
    """定时扫描系统中的 Python 进程（按进程名 python* / py.* 识别）。

    Qt 信号：
      snapshot_ready(list)   每次扫描后的最新进程列表（List[ProcInfo]）
      process_started(obj)   新出现的进程（ProcInfo）
      process_exited(obj)    消失的进程（ProcInfo）
    """

    snapshot_ready = Signal(list)
    process_started = Signal(object)
    process_exited = Signal(object)

    def __init__(self, interval: float = 2.0, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._known: Dict[int, ProcInfo] = {}
        self._procs: Dict[int, psutil.Process] = {}
        self._timer = QTimer(self)
        self._timer.setInterval(int(max(0.5, interval) * 1000))
        self._timer.timeout.connect(self.refresh)

    def start(self) -> None:
        self.refresh()
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def setInterval(self, seconds: float) -> None:
        self._timer.setInterval(int(max(0.5, seconds) * 1000))

    def snapshot(self) -> List[ProcInfo]:
        """给对话引擎用的当前快照（不触发扫描）。"""
        return list(self._known.values())

    @staticmethod
    def _is_python_name(name: str) -> bool:
        n = (name or "").lower()
        return n.startswith("python") or n.startswith("py.")

    def refresh(self) -> None:
        found: Dict[int, ProcInfo] = {}
        for proc in psutil.process_iter():
            try:
                name = proc.name()
            except psutil.Error:
                continue
            if not self._is_python_name(name):
                continue
            pid = proc.pid
            # 必须复用同一个 Process 对象，cpu_percent() 才能做两次采样间的差分
            proc = self._procs.setdefault(pid, proc)
            info = self._collect(proc, first=(pid not in self._known))
            if info is not None:
                found[pid] = info

        started = [found[p] for p in sorted(set(found) - set(self._known))]
        exited = [self._known[p] for p in sorted(set(self._known) - set(found))]
        self._known = found
        for pid in list(self._procs):
            if pid not in found:
                del self._procs[pid]

        # 先发启动/退出事件，再发快照：
        # 保证 UI 的"首帧保护"（_first_snapshot）对启动事件依然生效，避免开场刷屏
        for info in started:
            self.process_started.emit(info)
        for info in exited:
            self.process_exited.emit(info)
        self.snapshot_ready.emit(list(found.values()))

    @staticmethod
    def _collect(proc: psutil.Process, first: bool) -> Optional[ProcInfo]:
        """采集单个进程信息；权限不足或进程恰好消失时返回 None。"""
        try:
            name = proc.name()
            try:
                ppid = proc.ppid()
            except psutil.Error:
                ppid = 0
            try:
                exe = proc.exe()
            except psutil.Error:
                exe = ""
            try:
                raw_cmd = proc.cmdline()
            except psutil.Error:
                raw_cmd = []
            cmdline = _join_cmdline(raw_cmd)
            script = _script_name(raw_cmd)
            try:
                memory_mb = proc.memory_info().rss / (1024 * 1024)
            except psutil.Error:
                memory_mb = 0.0
            try:
                # 第一次见到该进程时先"点火"采样基准，本次 CPU 显示 0
                cpu = 0.0 if first else proc.cpu_percent(None)
            except psutil.Error:
                cpu = 0.0
            try:
                create_time = proc.create_time()
            except psutil.Error:
                create_time = time.time()
            # psutil 的 status() 在 Windows 上极其昂贵（实测占 70%+ CPU），
            # 且对活进程几乎恒为 running，不再逐个查询。
            status = "running"
            return ProcInfo(
                proc.pid, ppid, name, exe or name, cmdline,
                cpu, memory_mb, create_time, status, script,
            )
        except (psutil.NoSuchProcess, psutil.ZombieProcess, psutil.AccessDenied):
            return None
