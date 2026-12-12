"""事件日志：记录 Python 进程启动/退出历史，并给对话引擎提供近期上下文。"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Deque, List, Optional


@dataclass
class Event:
    ts: float          # unix 时间戳
    kind: str          # "started" / "exited"
    name: str          # 进程名
    pid: int
    cmdline: str = ""

    @property
    def time_text(self) -> str:
        return time.strftime("%H:%M:%S", time.localtime(self.ts))

    def describe(self) -> str:
        action = "启动" if self.kind == "started" else "退出"
        cmd = f"，命令：{self.cmdline}" if self.cmdline else ""
        return f"[{self.time_text}] {self.name} (pid={self.pid}) {action}{cmd}"


class EventLog:
    """进程事件的环形缓冲区（内存态）。"""

    def __init__(self, maxlen: int = 200) -> None:
        self._events: Deque[Event] = deque(maxlen=maxlen)

    def add(self, kind: str, name: str, pid: int, cmdline: str = "") -> Event:
        ev = Event(time.time(), kind, name, pid, cmdline)
        self._events.append(ev)
        return ev

    def recent(self, n: int = 20) -> List[Event]:
        items = list(self._events)
        return items[-n:]

    def recent_text(self, n: int = 10) -> str:
        """把近期事件整理成多行文本，供注入对话上下文。"""
        items = self.recent(n)
        if not items:
            return "（本轮扫描周期内暂无进程启动/退出事件）"
        return "\n".join(ev.describe() for ev in items)

    def tail_for_ui(self, n: int = 8) -> List[str]:
        return [ev.describe() for ev in self.recent(n)]
