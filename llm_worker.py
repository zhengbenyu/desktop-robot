"""后台大模型调用线程（主窗口与桌面宠物共用）。"""
from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtCore import QObject, QThread, Signal


class LlmWorker(QThread):
    """后台调用大模型，避免卡住界面。"""

    done = Signal(str)
    fail = Signal(str)

    def __init__(self, engine, history: List[Tuple[str, str]], user_msg: str,
                 parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._history = history
        self._user_msg = user_msg

    def run(self) -> None:
        try:
            reply = self._engine.chat(self._history, self._user_msg)
            self.done.emit(reply)
        except Exception as e:  # 网络/配置错误都以文本反馈到界面
            self.fail.emit(str(e))
