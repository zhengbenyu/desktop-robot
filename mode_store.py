"""模式存储：当前对话模式，存 mode.json。

monitor  = Python 监控（内置离线应答）
custom   = 自主 AI 模型（OpenAI 兼容 API，在设置里配置）
autoclaw = AutoClaw 机器人（通过文件桥接与 AutoClaw 本对话直连）
"""
from __future__ import annotations

import json
from typing import Optional

from config import app_dir

MODES = ("monitor", "custom", "autoclaw")
MODE_NAMES = {
    "monitor": "Python 监控",
    "custom": "自主 AI 模型",
    "autoclaw": "AutoClaw 机器人",
}


class ModeStore:
    def __init__(self) -> None:
        self.path = app_dir() / "mode.json"
        self.mode: str = "monitor"
        self._load()

    def _load(self) -> None:
        try:
            if self.path.exists():
                # utf-8-sig：兼容 PowerShell Set-Content 写入的 BOM
                data = json.loads(self.path.read_text(encoding="utf-8-sig"))
                m = data.get("mode")
                if m in MODES:
                    self.mode = m
        except Exception:
            pass

    def set(self, mode: str) -> None:
        if mode in MODES:
            self.mode = mode
            try:
                self.path.write_text(json.dumps({"mode": mode}), encoding="utf-8")
            except Exception:
                pass
