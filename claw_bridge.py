"""AutoClaw 文件桥：把用户消息写入收件箱，读取 AutoClaw 的回复。

方向：
  inbox/pet_to_claw.txt     机器人 → AutoClaw（每行一个 JSON：{"ts","text","context"}）
  outbox/claw_to_pet.jsonl  AutoClaw → 机器人（每行一个 JSON：{"text","ts"?}）

AutoClaw 侧通过工作区文件监听收到收件箱新消息；回复时向 outbox 追加一行即可。
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Optional

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from config import app_dir


class ClawBridge(QObject):
    reply_arrived = Signal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        base = app_dir()
        self.inbox = base / "inbox" / "pet_to_claw.txt"
        self.outbox = base / "outbox" / "claw_to_pet.jsonl"
        self.inbox.parent.mkdir(parents=True, exist_ok=True)
        self.outbox.parent.mkdir(parents=True, exist_ok=True)
        for f in (self.inbox, self.outbox):
            if not f.exists():
                f.touch()

        # 从文件末尾开始读（启动前的历史回复不回放）
        try:
            self._pos = self.outbox.stat().st_size
        except OSError:
            self._pos = 0

        self._watcher = QFileSystemWatcher([str(self.outbox)], self)
        self._watcher.fileChanged.connect(self._poll)
        # Windows 下偶发文件替换/快速追加漏触发，轻量化兜底巡检
        self._fallback_timer = QTimer(self)
        self._fallback_timer.setInterval(1800)
        self._fallback_timer.timeout.connect(self._check_size)
        self._fallback_timer.start()

    # ---------------- 发送 ----------------

    def send(self, text: str, context: str = "") -> None:
        rec = {
            "ts": datetime.now().isoformat(timespec="seconds"),
            "text": text,
            "context": context,
        }
        try:
            with open(self.inbox, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            pass

    # ---------------- 接收 ----------------

    def _check_size(self) -> None:
        try:
            size = self.outbox.stat().st_size
        except OSError:
            return
        if size != self._pos:
            self._poll()

    def _poll(self) -> None:
        try:
            size = self.outbox.stat().st_size
            if size < self._pos:
                self._pos = 0
            with open(self.outbox, "r", encoding="utf-8") as f:
                f.seek(self._pos)
                new = f.read()
                self._pos = f.tell()
        except OSError:
            new = ""
        for line in new.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                # 兼容纯文本行
                self.reply_arrived.emit(line)
                continue
            text = data.get("text") if isinstance(data, dict) else None
            if text:
                self.reply_arrived.emit(str(text))
        # 文件被替换时 watcher 会失效，重新挂上
        if str(self.outbox) not in self._watcher.files():
            self._watcher.addPath(str(self.outbox))
