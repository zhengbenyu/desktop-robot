"""PyDeskRobot 主窗口：聊天界面 + 进程监控面板 + 托盘 + 设置。"""
from __future__ import annotations

import html
import json
import os
import re
import time
from typing import List, Optional, Tuple

import psutil
from PySide6.QtCore import QObject, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame,
    QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLayout,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QPlainTextEdit, QPushButton, QSizePolicy, QSplitter, QSystemTrayIcon,
    QTabWidget, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
    QWidget,
)

from chat_engine import (
    EchoEngine, OpenAICompatibleEngine, build_context_block,
    build_user_message, make_engine,
)
from claw_bridge import ClawBridge
from config import AppConfig, APP_NAME, app_dir
from event_log import EventLog
from folder_tracker import FolderStore, RecentWatcher, _dkey, _wkey, _mkey
from island_ui import ISLAND_QSS, QuotaPage, make_sidebar_icon
from window_watcher import (
    AppsConfig, AppWindowWatcher, activate_window, find_installed_program,
    launch_program, list_visible_windows, list_claude_sessions,
    resume_claude_session,
)
from llm_worker import LlmWorker
from mode_store import MODES, MODE_NAMES, ModeStore
from monitor import ProcInfo, ProcessMonitor
from pet_window import PetPrefs, PetWindow
from quota_monitor import QuotaStore

MAX_HISTORY_TURNS = 24  # 保留给大模型的最近对话轮数

APP_QSS = """
QMainWindow, QDialog {
    background: #F5F7FA;
    color: #1F2329;
}
QMenuBar {
    background: #FFFFFF;
    border-bottom: 1px solid #E5E9F0;
    padding: 2px 6px;
}
QMenuBar::item {
    padding: 4px 10px;
    border-radius: 6px;
}
QMenuBar::item:selected {
    background: #EEF3FF;
    color: #2B65E3;
}
QGroupBox {
    background: #FFFFFF;
    border: 1px solid #E3E7EE;
    border-radius: 10px;
    margin-top: 10px;
    padding: 10px 8px 8px 8px;
    font-weight: 600;
    color: #2C3340;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    background: #F5F7FA;
    border-radius: 4px;
}
QTabWidget::pane {
    background: #FFFFFF;
    border: 1px solid #E3E7EE;
    border-radius: 10px;
    padding: 6px;
    top: -1px;
}
QTabBar::tab {
    background: #E9EEF5;
    color: #525B6C;
    padding: 6px 14px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 500;
}
QTabBar::tab:selected {
    background: #FFFFFF;
    color: #2B65E3;
    border: 1px solid #E3E7EE;
    border-bottom-color: #FFFFFF;
    font-weight: 600;
}
QTabBar::tab:hover:!selected {
    background: #DFE7F3;
}
QLineEdit, QPlainTextEdit, QComboBox, QDoubleSpinBox {
    background: #FFFFFF;
    border: 1px solid #D5DCE6;
    border-radius: 8px;
    padding: 5px 9px;
    color: #1F2329;
    selection-background-color: #4F8CFF;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {
    border: 1.5px solid #4F8CFF;
}
QPushButton {
    background: #FFFFFF;
    color: #2C3340;
    border: 1px solid #D5DCE6;
    border-radius: 8px;
    padding: 5px 12px;
    font-weight: 500;
}
QPushButton:hover {
    background: #F0F5FF;
    border-color: #9BBDFD;
    color: #2B65E3;
}
QPushButton:pressed {
    background: #E3EDFF;
}
QPushButton:disabled {
    background: #F2F4F7;
    color: #A0A8B4;
    border-color: #E3E7EE;
}
QPushButton#primaryBtn {
    background: #4F8CFF;
    color: #FFFFFF;
    border: none;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background: #3B78EB;
    color: #FFFFFF;
}
QPushButton#primaryBtn:pressed {
    background: #2F68D4;
}
QPushButton#primaryBtn:disabled {
    background: #A9C6FF;
    color: #FFFFFF;
}
QPushButton#chipBtn {
    background: #EEF3FF;
    color: #3567D6;
    border: 1px solid #D8E4FF;
    border-radius: 11px;
    padding: 2px 9px;
    font-size: 12px;
}
QPushButton#chipBtn:hover {
    background: #DCE8FF;
    border-color: #A5C2FF;
}
QTreeWidget, QListWidget {
    background: #FFFFFF;
    alternate-background-color: #F8FAFC;
    border: 1px solid #E5E9F0;
    border-radius: 8px;
    outline: none;
}
QTreeWidget::item, QListWidget::item {
    padding: 4px 2px;
    border-radius: 4px;
}
QTreeWidget::item:selected, QListWidget::item:selected {
    background: #E6F0FF;
    color: #1A3A7A;
}
QTreeWidget::item:hover:!selected, QListWidget::item:hover:!selected {
    background: #F3F7FD;
}
QHeaderView::section {
    background: #F4F6FA;
    color: #525B6C;
    border: none;
    border-right: 1px solid #E5E9F0;
    border-bottom: 1px solid #E5E9F0;
    padding: 5px 6px;
    font-weight: 600;
}
QStatusBar {
    background: #FFFFFF;
    border-top: 1px solid #E5E9F0;
    color: #525B6C;
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #CBD4E1;
    min-height: 24px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #9AA8BC;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""

API_PRESETS = (
    ("自定义 / 保持当前", "", ""),
    ("OpenAI", "https://api.openai.com/v1", "gpt-4o-mini"),
    ("DeepSeek", "https://api.deepseek.com/v1", "deepseek-chat"),
    ("Moonshot (Kimi)", "https://api.moonshot.cn/v1", "moonshot-v1-8k"),
    ("本地 Ollama", "http://127.0.0.1:11434/v1", "qwen2.5:7b"),
)

# 聊天里可直接说出的情绪词 -> 情绪键（用于切换大肥鱼表情）
EMOTION_WORDS = {
    "sad": ("哭脸", "委屈", "难过", "伤心", "裂开", "麻了"),
    "happy": ("开心", "高兴", "笑一个"),
    "angry": ("生气", "红温", "愤怒"),
    "ok": ("收到", "点赞"),
}
EMOTION_NAMES = {"sad": "哭脸", "happy": "开心", "angry": "生气", "ok": "收到"}
_STICKER_NUM_RE = re.compile(r"(\d{1,3})\s*号")


class UiState:
    """主窗口几何/比例/标签页记忆，存 ui_state.json。"""

    def __init__(self) -> None:
        self.path = app_dir() / "ui_state.json"
        self.x: Optional[int] = None
        self.y: Optional[int] = None
        self.w: Optional[int] = None
        self.h: Optional[int] = None
        self.maximized = False
        self.tab = 0
        self.splitter: list[int] = []
        self._load()

    def _load(self) -> None:
        try:
            if self.path.exists():
                data = json.loads(self.path.read_text(encoding="utf-8-sig"))
                self.x, self.y = data.get("x"), data.get("y")
                self.w, self.h = data.get("w"), data.get("h")
                self.maximized = bool(data.get("maximized", False))
                self.tab = int(data.get("tab", 0))
                sp = data.get("splitter")
                self.splitter = [int(x) for x in sp
                                 if isinstance(x, (int, float))] if isinstance(sp, list) else []
        except Exception:
            pass

    def capture(self, win) -> None:
        self.maximized = win.isMaximized()
        g = win.normalGeometry() if self.maximized else win.geometry()
        if g.width() > 100 and g.height() > 100:
            self.x, self.y = g.x(), g.y()
            self.w, self.h = g.width(), g.height()
        self.tab = win.tabs.currentIndex()
        self.splitter = list(win.splitter.sizes())

    def save(self) -> None:
        try:
            self.path.write_text(
                json.dumps({"x": self.x, "y": self.y, "w": self.w, "h": self.h,
                            "maximized": self.maximized, "tab": self.tab,
                            "splitter": self.splitter}, ensure_ascii=False),
                encoding="utf-8")
        except Exception:
            pass


class FlowLayout(QLayout):
    """自动折行的流式布局，避免按钮/标签行撑大窗口最小宽度。"""

    def __init__(self, parent: Optional[QWidget] = None, spacing: int = 6) -> None:
        super().__init__(parent)
        self._items: list = []
        self.setContentsMargins(0, 0, 0, 0)
        self._spacing = spacing

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize(0, 0)
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line_h = eff.x(), eff.y(), 0
        for item in self._items:
            sz = item.sizeHint()
            nxt_x = x + sz.width() + self._spacing
            if nxt_x - self._spacing > eff.right() + 1 and line_h > 0:
                x = eff.x()
                y += line_h + self._spacing
                nxt_x = x + sz.width() + self._spacing
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), sz))
            x = nxt_x
            line_h = max(line_h, sz.height())
        return y + line_h - rect.y() + m.bottom()


class FolderTree(QTreeWidget):
    """文件夹列表：内部拖动排序后发出 orderDropped。"""
    orderDropped = Signal()

    def dropEvent(self, event) -> None:  # noqa: N802
        super().dropEvent(event)
        self.orderDropped.emit()


def make_robot_icon(size: int = 64) -> QIcon:
    """程序化画一个机器人头像，免依赖图片文件。"""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    s = size / 64.0
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)

    def sc(*vals: float) -> list:
        return [v * s for v in vals]

    # 天线 + 灯
    p.setPen(QPen(QColor("#4F8CFF"), max(1.0, 3 * s)))
    p.drawLine(int(32 * s), int(16 * s), int(32 * s), int(7 * s))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#FFD166"))
    p.drawEllipse(*sc(27, 2, 10, 10))
    # 头
    p.setBrush(QColor("#4F8CFF"))
    p.drawRoundedRect(*sc(8, 16, 48, 40), 12 * s, 12 * s)
    # 眼睛
    p.setBrush(Qt.white)
    p.drawEllipse(*sc(17, 29, 11, 13))
    p.drawEllipse(*sc(36, 29, 11, 13))
    p.setBrush(QColor("#222222"))
    p.drawEllipse(*sc(21, 33, 5, 6))
    p.drawEllipse(*sc(40, 33, 5, 6))
    # 嘴
    p.setPen(QPen(QColor("#1F3B66"), max(1.0, 2 * s)))
    p.drawArc(*sc(24, 40, 16, 9), 30 * 16, 120 * 16)
    p.end()
    return QIcon(pm)


class NumItem(QTreeWidgetItem):
    """支持按 UserRole 里的数值排序的表格项。"""

    def __lt__(self, other: "QTreeWidgetItem") -> bool:  # type: ignore[override]
        col = self.treeWidget().sortColumn() if self.treeWidget() else 0
        a, b = self.data(col, Qt.UserRole), other.data(col, Qt.UserRole)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return a < b
        return self.text(col).lower() < other.text(col).lower()


class ChatView(QTextBrowser):
    """只读富文本聊天视图。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setOpenExternalLinks(False)
        self.setReadOnly(True)


class SettingsDialog(QDialog):
    """设置：监控间隔 + 大模型接入参数。"""

    def __init__(self, cfg: AppConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} 设置")
        self.setMinimumWidth(580)
        self.cfg = AppConfig()
        self.cfg.update_from(cfg)
        self._worker: Optional[LlmWorker] = None

        form = QFormLayout(self)
        form.setSpacing(10)

        self.interval = QDoubleSpinBox()
        self.interval.setRange(0.5, 60.0)
        self.interval.setSingleStep(0.5)
        self.interval.setSuffix(" 秒")
        self.interval.setValue(cfg.monitor_interval)
        form.addRow("进程扫描间隔", self.interval)

        self.backend = QComboBox()
        self.backend.addItem("内置离线应答（无需联网）", "echo")
        self.backend.addItem("OpenAI 兼容大模型 API", "openai_compatible")
        self.backend.setCurrentIndex(1 if cfg.llm_backend == "openai_compatible" else 0)
        form.addRow("对话引擎", self.backend)

        self.preset = QComboBox()
        for label, base, mdl in API_PRESETS:
            self.preset.addItem(label, (base, mdl))
        self.preset.currentIndexChanged.connect(self._apply_preset)
        form.addRow("服务商预设", self.preset)

        self.api_base = QLineEdit(cfg.api_base)
        self.api_base.setPlaceholderText(
            "例如 https://api.openai.com/v1 、https://api.deepseek.com/v1 ，"
            "本地 Ollama 填 http://127.0.0.1:11434/v1")
        form.addRow("API 地址 (api_base)", self.api_base)

        key_row = QHBoxLayout()
        key_row.setSpacing(6)
        self.api_key = QLineEdit(cfg.api_key)
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.setPlaceholderText("本地 Ollama 等可留空")
        self._show_key_btn = QPushButton("显示")
        self._show_key_btn.setCheckable(True)
        self._show_key_btn.setFixedWidth(56)
        self._show_key_btn.toggled.connect(
            lambda on: (
                self.api_key.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password),
                self._show_key_btn.setText("隐藏" if on else "显示"),
            ))
        key_row.addWidget(self.api_key, 1)
        key_row.addWidget(self._show_key_btn)
        form.addRow("API Key", key_row)

        self.model = QLineEdit(cfg.model)
        self.model.setPlaceholderText("例如 gpt-4o-mini、deepseek-chat、llama3.1")
        form.addRow("模型名称", self.model)

        self.temperature = QDoubleSpinBox()
        self.temperature.setRange(0.0, 2.0)
        self.temperature.setSingleStep(0.1)
        self.temperature.setValue(cfg.temperature)
        form.addRow("temperature", self.temperature)

        self.system_prompt = QPlainTextEdit(cfg.system_prompt)
        self.system_prompt.setFixedHeight(90)
        form.addRow("系统提示词", self.system_prompt)

        test_row = QHBoxLayout()
        self.test_btn = QPushButton("测试连接")
        self.test_btn.clicked.connect(self._run_test)
        self.test_label = QLabel("")
        self.test_label.setWordWrap(True)
        test_row.addWidget(self.test_btn)
        test_row.addWidget(self.test_label, 1)
        form.addRow("API 连通性", test_row)

        self.backend.currentIndexChanged.connect(self._sync_enabled)
        self._sync_enabled()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _apply_preset(self, _idx: int) -> None:
        data = self.preset.currentData()
        if not data:
            return
        base, mdl = data
        if base:
            self.api_base.setText(base)
        if mdl:
            self.model.setText(mdl)
        if base or mdl:
            self.backend.setCurrentIndex(1)

    def _sync_enabled(self) -> None:
        is_api = self.backend.currentData() == "openai_compatible"
        for w in (self.preset, self.api_base, self.api_key, self._show_key_btn,
                  self.model, self.temperature, self.system_prompt, self.test_btn):
            w.setEnabled(is_api)

    def _collect(self) -> AppConfig:
        c = AppConfig()
        c.monitor_interval = self.interval.value()
        c.llm_backend = self.backend.currentData()
        c.api_base = self.api_base.text().strip()
        c.api_key = self.api_key.text().strip()
        c.model = self.model.text().strip()
        c.temperature = self.temperature.value()
        c.system_prompt = self.system_prompt.toPlainText().strip() or AppConfig.system_prompt
        return c

    def _run_test(self) -> None:
        cfg = self._collect()
        if cfg.llm_backend != "openai_compatible":
            return
        if self._worker is not None and self._worker.isRunning():
            return
        self.test_btn.setEnabled(False)
        self.test_label.setText("测试中…")
        self._worker = LlmWorker(OpenAICompatibleEngine(cfg), [], "ping", self)
        self._worker.done.connect(
            lambda r: self._test_result(True, f"连接成功，模型已回复 {len(r)} 字符"))
        self._worker.fail.connect(lambda e: self._test_result(False, e))
        self._worker.finished.connect(lambda: self.test_btn.setEnabled(True))
        self._worker.start()

    def _test_result(self, ok: bool, text: str) -> None:
        self.test_label.setText(("✅ " if ok else "❌ ") + text)

    def _stop_worker(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.quit()
            self._worker.wait(1200)

    def accept(self) -> None:  # noqa: D102
        self._stop_worker()
        self.cfg = self._collect()
        super().accept()

    def reject(self) -> None:  # noqa: D102
        self._stop_worker()
        super().reject()


class MainWindow(QMainWindow):
    # LLM 线程回调（跨线程转发）
    _llm_ok = Signal(str)
    _llm_err = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.cfg = AppConfig.load()
        self.mode_store = ModeStore()
        self.engine = self._make_active_engine()
        self.bridge = ClawBridge(self)
        self.bridge.reply_arrived.connect(self._on_claw_reply)
        self._claw_user: Optional[str] = None
        self._crash_hist: dict[str, list[float]] = {}
        self._crash_flag_until: dict[str, float] = {}
        self.folder_store = FolderStore(self)
        self.recent_watcher = RecentWatcher(self.folder_store, self)
        self.recent_watcher.folders_seen.connect(self._on_recent_folders)
        self.apps_cfg = AppsConfig()
        self.app_watcher = AppWindowWatcher(self.apps_cfg.keywords, self)
        self.app_watcher.windows_updated.connect(self._on_app_windows)
        self._app_windows: list[dict] = []
        self.event_log = EventLog(maxlen=300)
        self.monitor = ProcessMonitor(self.cfg.monitor_interval, self)
        self.quota_store = QuotaStore(self)
        self.quota_store.updated.connect(self._on_quota_updated)
        self._history: List[Tuple[str, str]] = []
        self._pending_user_text: Optional[str] = None
        self._busy = False
        self._rows = {}  # pid -> QTreeWidgetItem
        self._first_snapshot = False
        self._really_quit = False
        self._history_loaded = False
        self._worker: Optional[LlmWorker] = None
        self._llm_ok.connect(self._on_llm_done)
        self._llm_err.connect(self._on_llm_fail)
        self.initial_pids: set = set()
        self.pet_prefs = PetPrefs()
        self.pet: Optional[PetWindow] = None

        self.setStyleSheet(ISLAND_QSS)
        self._build_ui()
        self._build_tray()
        self._wire_monitor()

        self._append_bot(
            "你好，我是 PyDeskRobot 🤖\n"
            "我现在正盯着这台电脑上的 Python 进程，有启动/退出都会告诉你。\n"
            "你可以直接问我：\n"
            "　· 现在有哪些 Python 进程？\n"
            "　· 谁最占 CPU？\n"
            "　· pid=123 是什么？\n"
            "想让我像真正的 AI 一样聊天，点菜单「设置」接入大模型 API 即可。"
        )
        self.monitor.start()
        self.initial_pids = {p.pid for p in self.monitor.snapshot()}
        self.quota_store.start()
        self.recent_watcher.start()
        self.app_watcher.start()
        self._folder_timer = QTimer(self)
        self._folder_timer.setInterval(60000)
        self._folder_timer.timeout.connect(self._folder_refresh)
        self._folder_timer.start()
        self.folder_store.changed.connect(self._folder_refresh)
        # ---- 恢复上次的窗口大小/比例与标签页 ----
        self.ui_state = UiState()
        self._ui_save_timer = QTimer(self)
        self._ui_save_timer.setSingleShot(True)
        self._ui_save_timer.setInterval(800)
        self._ui_save_timer.timeout.connect(self._save_ui_state)
        self._restore_ui()
        self._update_status()
        if self.pet_prefs.enabled:
            self.pet = PetWindow(self)
            self.pet.show()

    # ---------------- UI 构建 ----------------

    def _build_ui(self) -> None:
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(make_robot_icon())
        self.resize(1080, 680)

        central = QWidget(self)
        outer_lay = QHBoxLayout(central)
        outer_lay.setContentsMargins(0, 0, 0, 0)
        outer_lay.setSpacing(0)

        # ---- 岛仔风格左侧导航栏 ----
        sidebar = QFrame(central)
        sidebar.setObjectName("islandSidebar")
        sidebar.setFixedWidth(182)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(10, 12, 10, 12)
        sb_lay.setSpacing(8)
        sb_title = QLabel("控制台")
        sb_title.setObjectName("islandSidebarTitle")
        sb_lay.addWidget(sb_title)
        self.nav_search = QLineEdit()
        self.nav_search.setObjectName("islandSearch")
        self.nav_search.setPlaceholderText("搜索功能…")
        self.nav_search.setClearButtonEnabled(True)
        self.nav_search.textChanged.connect(self._filter_nav)
        sb_lay.addWidget(self.nav_search)

        self.nav_list = QListWidget()
        self.nav_list.setObjectName("islandNavList")
        self.nav_list.setIconSize(QSize(22, 22))
        self.nav_list.setSpacing(2)
        for nav_id, label, color, glyph in (
            ("tab:3", "AI 额度", "#16A34A", "额"),
            ("tab:0", "进程监控", "#2563EB", "监"),
            ("tab:1", "文件夹", "#EA580C", "夹"),
            ("tab:2", "Claude 窗口", "#7C3AED", "窗"),
            ("act:settings", "常规设置", "#6B7280", "设"),
            ("act:pet", "桌面宠物", "#06B6D4", "宠"),
        ):
            ni = QListWidgetItem(make_sidebar_icon(color, glyph, 22), label)
            ni.setData(Qt.UserRole, nav_id)
            self.nav_list.addItem(ni)
        self.nav_list.itemClicked.connect(self._on_nav_clicked)
        sb_lay.addWidget(self.nav_list, 1)
        outer_lay.addWidget(sidebar)

        # ---- 右侧主工作区容器 ----
        content_wrap = QWidget(central)
        content_wrap.setObjectName("islandContentWrap")
        lay = QHBoxLayout(content_wrap)
        lay.setContentsMargins(10, 10, 10, 10)
        splitter = QSplitter(Qt.Horizontal, content_wrap)
        self.splitter = splitter
        splitter.splitterMoved.connect(lambda *_: self._schedule_ui_save())
        lay.addWidget(splitter)
        outer_lay.addWidget(content_wrap, 1)
        self.setCentralWidget(central)

        # ---- 左：聊天区 ----
        chat_panel = QWidget()
        chat_panel.setMinimumWidth(200)
        v = QVBoxLayout(chat_panel)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)

        chat_top = FlowLayout(spacing=6)
        mode_lbl = QLabel("对话模式:")
        self.mode_combo = QComboBox()
        for m in MODES:
            self.mode_combo.addItem(MODE_NAMES[m], m)
        self.mode_combo.setCurrentIndex(max(0, MODES.index(self.mode_store.mode)))
        self.mode_combo.currentIndexChanged.connect(
            lambda _i: self.set_mode(self.mode_combo.currentData()))
        self._pet_toggle_btn = QPushButton("隐藏宠物" if self.pet_prefs.enabled else "显示宠物")
        self._pet_toggle_btn.clicked.connect(self.toggle_pet)
        b_clear_chat = QPushButton("清空")
        b_clear_chat.clicked.connect(self.clear_chat)
        b_settings = QPushButton("设置")
        b_settings.clicked.connect(self.open_settings)
        for w_top in (mode_lbl, self.mode_combo, self._pet_toggle_btn, b_clear_chat, b_settings):
            chat_top.addWidget(w_top)
        v.addLayout(chat_top)

        self.chat_view = ChatView()
        self.chat_view.setStyleSheet(
            "QTextBrowser{background:#F0F3F8;border:1px solid #E2E7EF;border-radius:10px;padding:4px;}")
        v.addWidget(self.chat_view, 1)

        chips_row = FlowLayout(spacing=6)
        for label, prompt in (
            ("AI 额度", "查看 AI 额度"),
            ("进程列表", "现在有哪些 Python 进程？"),
            ("谁最占 CPU", "谁最占 CPU？"),
            ("谁最吃内存", "谁最吃内存？"),
            ("近期事件", "刚才有什么进程启动或退出了？"),
            ("文件夹排行", "文件夹排行"),
            ("Claude 窗口", "claude窗口列表"),
        ):
            chip = QPushButton(label)
            chip.setObjectName("chipBtn")
            chip.setCursor(Qt.PointingHandCursor)
            chip.clicked.connect(lambda _c=False, p=prompt: self._send_quick(p))
            chips_row.addWidget(chip)
        v.addLayout(chips_row)

        input_row = QHBoxLayout()
        input_row.setSpacing(6)
        self.input = QLineEdit()
        self.input.setPlaceholderText("和机器人说话，回车发送（例如：现在有哪些 Python 进程？）")
        self.input.returnPressed.connect(self.send_chat)
        self.send_btn = QPushButton("发送")
        self.send_btn.setObjectName("primaryBtn")
        self.send_btn.setCursor(Qt.PointingHandCursor)
        self.send_btn.clicked.connect(self.send_chat)
        input_row.addWidget(self.input, 1)
        input_row.addWidget(self.send_btn)
        v.addLayout(input_row)
        splitter.addWidget(chat_panel)

        # ---- 右：监控面板 ----
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(6)

        proc_group = QGroupBox("Python 进程监控")
        pv = QVBoxLayout(proc_group)

        proc_top = QHBoxLayout()
        proc_top.setSpacing(6)
        self.proc_summary = QLabel("进程统计中…")
        self.proc_summary.setStyleSheet("color:#4B5565;font-size:12px;font-weight:500;")
        self.proc_search = QLineEdit()
        self.proc_search.setPlaceholderText("搜索名称 / PID / 命令行…")
        self.proc_search.setClearButtonEnabled(True)
        self.proc_search.setMaximumWidth(220)
        self.proc_search.textChanged.connect(self._filter_procs)
        proc_top.addWidget(self.proc_summary, 1)
        proc_top.addWidget(self.proc_search)
        pv.addLayout(proc_top)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["名称", "PID", "CPU%", "内存MB", "运行时长", "状态", "命令行"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(2, Qt.DescendingOrder)
        header = self.tree.header()
        header.setSectionResizeMode(6, QHeaderView.Stretch)
        for col, w in ((0, 130), (1, 62), (2, 56), (3, 74), (4, 88), (5, 64)):
            header.resizeSection(col, w)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._proc_menu)
        self.tree.itemDoubleClicked.connect(self._proc_activate_row)
        pv.addWidget(self.tree)

        monitor_row = QHBoxLayout()
        self.pause_btn = QPushButton("暂停监控")
        self.pause_btn.clicked.connect(self.toggle_monitor)
        b_refresh_now = QPushButton("立即刷新")
        b_refresh_now.clicked.connect(self.monitor.refresh)
        self.notify_cb = QCheckBox("启动/退出提醒我")
        self.notify_cb.setChecked(True)
        monitor_row.addWidget(self.pause_btn)
        monitor_row.addWidget(b_refresh_now)
        monitor_row.addWidget(self.notify_cb, 1)
        pv.addLayout(monitor_row)
        rv.addWidget(proc_group, 3)

        event_group = QGroupBox("近期进程事件")
        ev = QVBoxLayout(event_group)
        self.event_list = QListWidget()
        ev.addWidget(self.event_list)
        rv.addWidget(event_group, 2)

        tabs = QTabWidget()
        tabs.setMinimumWidth(200)
        tabs.addTab(right, "进程监控")
        tabs.addTab(self._build_folder_tab(), "文件夹")
        tabs.addTab(self._build_claude_tab(), "Claude 窗口")
        self.quota_page = QuotaPage(self.quota_store, self)
        tabs.addTab(self.quota_page, "AI 额度")
        self.tabs = tabs
        tabs.currentChanged.connect(self._on_tab_changed)
        splitter.addWidget(tabs)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([620, 420])

        # ---- 菜单 ----
        menu = self.menuBar().addMenu("菜单")

        # 对话模式（三选一）
        mode_menu = menu.addMenu("对话模式")
        self._mode_group = QActionGroup(self)
        self._mode_group.setExclusive(True)
        self._mode_actions = {}
        for m in MODES:
            a = QAction(MODE_NAMES[m], mode_menu)
            a.setCheckable(True)
            a.setChecked(self.mode_store.mode == m)
            a.triggered.connect(lambda _c=False, mm=m: self.set_mode(mm))
            self._mode_group.addAction(a)
            self._mode_actions[m] = a
            mode_menu.addAction(a)
        menu.addSeparator()

        act_settings = QAction("设置…", self)
        act_settings.triggered.connect(self.open_settings)
        act_clear = QAction("清空对话", self)
        act_clear.triggered.connect(self.clear_chat)
        act_pet = QAction("桌面宠物", self)
        act_pet.setCheckable(True)
        act_pet.setChecked(self.pet_prefs.enabled)
        act_pet.triggered.connect(self.toggle_pet)
        self._act_pet = act_pet
        act_about = QAction("关于", self)
        act_about.triggered.connect(lambda: QMessageBox.about(
            self, "关于",
            f"{APP_NAME}\n\n一个监视本机 Python 进程、并能和你对话的桌面机器人。\n"
            "当前引擎：" + self.engine.name +
            ("\n（可在设置中接入 OpenAI 兼容大模型）" if self.engine.name == "echo" else "")))
        menu.addAction(act_pet)
        menu.addSeparator()
        menu.addAction(act_settings)
        menu.addAction(act_clear)
        menu.addAction(act_about)

        self.statusBar().showMessage("监控启动中…")

    def _build_tray(self) -> None:
        self.tray: Optional[QSystemTrayIcon] = None
        self._tray_act_pet: Optional[QAction] = None
        self._tray_mode_actions: dict[str, QAction] = {}
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(make_robot_icon(), self)
        tray_menu = QMenu()
        act_show = QAction("显示主窗口", tray_menu)
        act_show.triggered.connect(self.show_from_tray)
        tray_menu.addAction(act_show)
        self._tray_act_pet = QAction("显示桌面宠物", tray_menu)
        self._tray_act_pet.setCheckable(True)
        self._tray_act_pet.setChecked(self.pet_prefs.enabled)
        self._tray_act_pet.triggered.connect(self.toggle_pet)
        tray_menu.addAction(self._tray_act_pet)
        tray_mode_menu = tray_menu.addMenu("对话模式")
        tray_mode_group = QActionGroup(self)
        tray_mode_group.setExclusive(True)
        for m in MODES:
            a = QAction(MODE_NAMES[m], tray_mode_menu)
            a.setCheckable(True)
            a.setChecked(self.mode_store.mode == m)
            a.triggered.connect(lambda _c=False, mm=m: self.set_mode(mm))
            tray_mode_group.addAction(a)
            self._tray_mode_actions[m] = a
            tray_mode_menu.addAction(a)
        tray_menu.addSeparator()
        act_quit = QAction("退出", tray_menu)
        act_quit.triggered.connect(self.quit_app)
        tray_menu.addAction(act_quit)
        self.tray.setContextMenu(tray_menu)
        self.tray.setToolTip(APP_NAME + " — Python 进程监控助手")
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def show_from_tray(self) -> None:
        self.showNormal()
        # Windows 前台锁定：后台进程直接 raise/activate 常被压在其它全屏窗口后面，
        # 先短暂置顶把窗口顶到最前，约 1 秒后取消置顶
        if not (self.windowFlags() & Qt.WindowStaysOnTopHint):
            self._topmost_blink = True
            self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        self.show()
        self.raise_()
        self.activateWindow()
        QTimer.singleShot(900, self._drop_topmost)

    def _drop_topmost(self) -> None:
        if getattr(self, "_topmost_blink", False):
            self._topmost_blink = False
            was_visible = self.isVisible()
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowStaysOnTopHint)
            if was_visible:
                self.show()   # setWindowFlags 会隐藏窗口，仅在仍显示时重新 show

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.DoubleClick:
            self.show_from_tray()

    def _wire_monitor(self) -> None:
        self.monitor.snapshot_ready.connect(self.on_snapshot)
        self.monitor.process_started.connect(lambda p: self.on_proc_event("started", p))
        self.monitor.process_exited.connect(lambda p: self.on_proc_event("exited", p))

    # ---------------- 监控槽 ----------------

    def on_snapshot(self, procs: list) -> None:
        # 窗口标题映射：pid 本身 / 父进程（cmd 宿主）→ 控制台窗口标题
        wins = list_visible_windows()
        by_pid: dict[int, dict] = {}
        for w in wins:
            by_pid.setdefault(w["pid"], w)
        seen = set()
        for p in procs:
            seen.add(p.pid)
            item = self._rows.get(p.pid)
            if item is None:
                item = NumItem()
                item.setData(1, Qt.UserRole, p.pid)
                self.tree.addTopLevelItem(item)
                self._rows[p.pid] = item
            w = by_pid.get(p.pid) or by_pid.get(p.ppid)
            name = (w["title"] if w else "") or (p.script or "—")
            hwnd = w["hwnd"] if w else 0
            item.setText(0, name)
            item.setToolTip(0, p.cmdline or p.exe)
            item.setData(0, Qt.UserRole + 1, hwnd)
            item.setData(1, Qt.UserRole, p.pid)
            item.setText(1, str(p.pid))
            item.setData(2, Qt.UserRole, p.cpu_percent)
            item.setText(2, f"{p.cpu_percent:.1f}")
            item.setData(3, Qt.UserRole, p.memory_mb)
            item.setText(3, f"{p.memory_mb:.0f}")
            item.setData(4, Qt.UserRole, p.age_seconds)
            item.setText(4, p.age_text)
            item.setText(5, p.status)
            cmd = p.cmdline or p.exe
            item.setText(6, cmd)
            item.setToolTip(6, cmd)
        for pid in list(self._rows):
            if pid not in seen:
                self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(self._rows[pid]))
                del self._rows[pid]
        if not self._first_snapshot:
            self._first_snapshot = True
        total_cpu = sum(p.cpu_percent for p in procs)
        total_mem = sum(p.memory_mb for p in procs)
        if hasattr(self, "proc_summary"):
            self.proc_summary.setText(
                f"共 {len(procs)} 个进程 · 合计 CPU {total_cpu:.1f}% · 内存 {total_mem:.0f} MB")
        self._filter_procs()
        self._update_status(len(procs))

    def _filter_procs(self) -> None:
        if not hasattr(self, "proc_search"):
            return
        kw = self.proc_search.text().strip().lower()
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if not kw:
                it.setHidden(False)
                continue
            hay = " ".join((it.text(0), it.text(1), it.text(6))).lower()
            it.setHidden(kw not in hay)

    def on_proc_event(self, kind: str, p: ProcInfo) -> None:
        ev = self.event_log.add(kind, p.name, p.pid, p.cmdline)
        self.event_list.insertItem(0, ev.describe())
        while self.event_list.count() > 100:
            self.event_list.takeItem(self.event_list.count() - 1)
        verb = "启动" if kind == "started" else "退出"
        label = p.script or p.name
        text = f"检测到 {label} (pid={p.pid}) {verb}" + (f"：{p.cmdline}" if p.cmdline else "")
        # 监控刚启动那一下的存量进程不算"新启动"，避免刷屏
        if kind == "started" and not self._first_snapshot:
            return
        kind2 = self._track_stability(kind, p)
        if self.pet is not None:
            self.pet.react_event(kind2)
        if self.notify_cb.isChecked():
            self._append_system(text)
            if self.tray is not None:
                self.tray.showMessage("PyDeskRobot", text[:180],
                                      QSystemTrayIcon.Information, 4000)

    def _track_stability(self, kind: str, p: ProcInfo) -> str:
        """同一命令 5 分钟内多次短命退出 -> 疑似崩溃循环。返回：crash/started/exited。"""
        key = (p.cmdline or p.exe)[:200]
        now = time.time()
        if kind == "started":
            return "started"
        if p.age_seconds >= 90:
            return "exited"
        hist = [t for t in self._crash_hist.get(key, []) if t >= now - 300]
        hist.append(now)
        self._crash_hist[key] = hist
        if len(hist) >= 2 and now > self._crash_flag_until.get(key, 0.0):
            self._crash_flag_until[key] = now + 300
            self._append_system(f"⚠️ 疑似崩溃循环：{key[:70]} 在 5 分钟内反复退出。")
            return "crash"
        return "exited"

    def toggle_monitor(self) -> None:
        if self.pause_btn.text() == "暂停监控":
            self.monitor.stop()
            self.pause_btn.setText("恢复监控")
        else:
            self.monitor.start()
            self.pause_btn.setText("暂停监控")
        self._update_status()

    def _update_status(self, n: Optional[int] = None) -> None:
        paused = self.pause_btn.text() == "恢复监控"
        if n is None:
            n = self.tree.topLevelItemCount()
        state = "已暂停" if paused else f"每 {self.cfg.monitor_interval:g} 秒刷新"
        quota_part = ""
        if hasattr(self, "quota_store") and self.quota_store.codex.available and self.quota_store.codex.primary:
            rem = self.quota_store.codex.primary.remaining_percent
            quota_part = f" · Codex 剩余 {rem:.0f}%"
        self.statusBar().showMessage(
            f"共 {n} 个 Python 进程 · {state} · 模式：{MODE_NAMES[self.mode_store.mode]}"
            f" · 引擎：{self.engine.name}{quota_part}")

    def _on_quota_updated(self) -> None:
        self._update_status()
        if self.pet is not None:
            self.pet._refresh_tooltip()
            self.pet.update()

    def _filter_nav(self) -> None:
        kw = self.nav_search.text().strip().lower()
        for i in range(self.nav_list.count()):
            it = self.nav_list.item(i)
            it.setHidden(bool(kw) and kw not in it.text().lower())

    def _on_nav_clicked(self, item: QListWidgetItem) -> None:
        nav_id = item.data(Qt.UserRole) or ""
        if nav_id.startswith("tab:"):
            idx = int(nav_id.split(":", 1)[1])
            if 0 <= idx < self.tabs.count():
                self.tabs.setCurrentIndex(idx)
        elif nav_id == "act:settings":
            self.open_settings()
        elif nav_id == "act:pet":
            self.toggle_pet()

    def _sync_nav_selection(self, tab_idx: int) -> None:
        if not hasattr(self, "nav_list"):
            return
        target = f"tab:{tab_idx}"
        for i in range(self.nav_list.count()):
            it = self.nav_list.item(i)
            if it.data(Qt.UserRole) == target:
                self.nav_list.setCurrentItem(it)
                break

    # ---------------- 聊天 ----------------

    def local_intent(self, text: str) -> Optional[str]:
        """聊天里的本地意图：选表情 / 切模式。命中返回回复文本，未命中返回 None。"""
        low = text.lower()
        # ---- AI 额度查询 ----
        if re.search(r"(额度|余量|配额|quota)", low):
            self.quota_store.refresh()
            return "📊 AI 额度实时状态：\n" + "\n".join("· " + l for l in self.quota_store.summary_lines())
        # ---- 对话模式切换 ----
        if "模式" in text:
            if "autoclaw" in low:
                self.set_mode("autoclaw")
                return "已切换到 AutoClaw 机器人模式：你说的每句话都会送到我这边。"
            if "自主" in text or "大模型" in text or "自己的模型" in text:
                self.set_mode("custom")
                if self.cfg.llm_backend != "openai_compatible" or not self.cfg.api_base:
                    return "已切换到自主 AI 模型。还没配置 API：菜单→设置 里填写地址与模型名。"
                return "已切换到自主 AI 模型，直接说话就行。"
            if "监控" in text or "本地" in text or "离线" in text:
                self.set_mode("monitor")
                return "已切换到 Python 监控模式（离线应答）。"
        # ---- 形象切换 ----
        if re.search(r"(形象|皮肤)", text):
            if re.search(r"(gpt|chatgpt)", low):
                if self.pet:
                    self.pet._set_skin("gpt")
                return "已切换到 GPT 机器人形象 🤖"
            if "经典" in text:
                if self.pet:
                    self.pet._set_skin("robot")
                return "已切换到经典机器人形象 🤖"
            if "表情包" in text:
                if self.pet:
                    self.pet._set_skin("fish")
                return "已切换到表情包版大肥鱼 🐟"
            if "丝滑" in text or "大肥鱼" in text:
                if self.pet:
                    self.pet._set_skin("fish_hd")
                return "已切换到丝滑版大肥鱼 🐟"
            return "想换成哪个形象？GPT 机器人 / 丝滑大肥鱼 / 表情包大肥鱼 / 经典机器人"
        # ---- 宠物大小 ----
        if self.pet is not None and re.search(r"(变大|放大|大一点)", text):
            self.pet.set_scale(self.pet._scale + 0.15)
            return f"好嘞，变大到 {int(round(self.pet._scale * 100))}% 🔍"
        if self.pet is not None and re.search(r"(变小|缩小|小一点)", text):
            self.pet.set_scale(self.pet._scale - 0.15)
            return f"好嘞，变小到 {int(round(self.pet._scale * 100))}% 🔎"
        if self.pet is not None and re.search(r"((恢复|默认|正常).{0,2}大小)", text):
            self.pet.set_scale(1.0)
            return "宠物大小已恢复 100%"
        # ---- Claude / Codex 窗口 ----
        if (("claude" in low) or ("codex" in low) or ("chatgpt" in low)
                or ("dsh" in low)) and re.search(r"(窗口|打开|切换|列表|哪个)", text):
            wins = self.app_watcher.refresh()
            if not wins:
                return "未检测到 Claude/Codex/DSH 窗口。程序没在运行的话，点「Claude 窗口」标签 → 启动程序。"
            if re.search(r"(列表|哪些|几个)", low):
                lines = [f"{i}. {w['title']} (pid={w['pid']})" for i, w in enumerate(wins, 1)]
                return f"共 {len(wins)} 个窗口：\n" + "\n".join(lines)
            if "历史" in text or "会话记录" in text:
                sessions = list_claude_sessions(8)
                if not sessions:
                    return "没有找到 Claude 历史会话文件。"
                lines = [f"{i}. {s['title'][:40]} ({s['mtime_text']})"
                         for i, s in enumerate(sessions, 1)]
                return "最近的历史会话：\n" + "\n".join(lines) + "\n（在「Claude 窗口」标签双击即可恢复）"
            m2 = re.search(r"第\s*(\d+)\s*个|(\d+)\s*号窗口", text)
            idx = int(m2.group(1) or m2.group(2)) if m2 else None
            target = wins[idx - 1] if idx and 1 <= idx <= len(wins) else wins[0]
            activate_window(target["hwnd"])
            return (f"已切换到：{target['title']}（共 {len(wins)} 个窗口；"
                    f"说“打开claude窗口 2”可切到第 2 个）")
        # ---- 文件夹 ----
        if (("文件夹" in text) or ("目录" in text) or ("folder" in low)) \
                and not re.search(r"\d{1,3}\s*号", text):
            rep = self._folder_intent(text)
            if rep is not None:
                return rep
        # ---- 大肥鱼表情 ----
        wants = (("表情" in text) or ("换一张" in text) or ("固定" in text)
                 or ("随便" in low) or ("随机" in low))
        if not wants:
            return None
        if self.pet is None:
            return "宠物当前没在显示：菜单 → 桌面宠物 打开后再说～"
        if "随便" in text or "不固定" in text or "随机" in text:
            self.pet.unset_sticker_fixed()
            return "好，表情恢复随机切换～"
        m = _STICKER_NUM_RE.search(text)
        if m:
            num = int(m.group(1))
            if not 1 <= num <= 100:
                return "表情编号范围是 1-100。"
            if self.pet.is_disabled(num):
                return f"№ {num} 号有底纹，已被禁用啦，换一张吧～"
            if self.pet.prefs.skin != "fish":
                self.pet._set_skin("fish")
            if self.pet.set_sticker_fixed(num):
                return f"已固定 № {num} 号表情 🐟（说“随便换”解除）"
            return f"№ {num} 号不可用（可能已禁用）。"
        for emo, words in EMOTION_WORDS.items():
            if any(w in text for w in words):
                if self.pet._resolved_skin == "fish_hd":
                    act = {"sad": "error", "happy": "tail", "angry": "poke",
                           "ok": "success"}.get(emo)
                    if act:
                        self.pet.play_action(act, once=True)
                        return f"来了，{EMOTION_NAMES.get(emo, emo)}表情 🐟（说“随便换”回到日常）"
                nums = [n for n in self.pet._emotion_map.get(emo, [])
                        if self.pet._idx_by_number(n) is not None]
                if nums:
                    self.pet.set_sticker_fixed(nums[0])
                    return f"已切换到{EMOTION_NAMES.get(emo, emo)}表情 🐟（说“随便换”解除）"
        if "换一张" in text:
            self.pet.next_sticker()
            return "换了一张，喜欢就告诉我编号～"
        return None

    def _send_quick(self, text: str) -> None:
        if self._busy:
            return
        self.input.setText(text)
        self.send_chat()

    def send_chat(self) -> None:
        text = self.input.text().strip()
        if not text or self._busy:
            return
        self.input.clear()
        self._append_bubble("user", text)

        handled = self.local_intent(text)
        if handled is not None:
            self._append_bubble("bot", handled)
            return

        procs = self.monitor.snapshot()
        events_text = self.event_log.recent_text(8)

        if self.mode_store.mode == "autoclaw":
            self._history.append(("user", text))
            self._trim_history()
            if self.pet is not None:
                self.pet.set_busy("autoclaw")
            self._append_system("已发送给 AutoClaw，等待回复…")
            self.bridge.send(text, build_context_block(procs, events_text))
            return

        if isinstance(self.engine, EchoEngine):
            if self.mode_store.mode == "custom":
                self._append_system(
                    "尚未配置模型：请到 菜单→设置 选择 OpenAI 兼容 API 并填写地址与模型。")
                return
            reply = self.engine.reply(text, procs, events_text)
            self._append_bubble("bot", reply)
            self._history.append(("user", text))
            self._history.append(("assistant", reply))
            self._trim_history()
            return

        # 大模型后端：后台线程调用
        self._busy = True
        self._pending_user_text = text
        self.send_btn.setEnabled(False)
        self.input.setEnabled(False)
        self.send_btn.setText("思考中…")
        if self.pet is not None:
            self.pet.set_busy("custom")
        user_msg = build_user_message(text, build_context_block(procs, events_text))
        self._worker = LlmWorker(self.engine, list(self._history), user_msg, self)
        self._worker.done.connect(self._llm_ok)
        self._worker.fail.connect(self._llm_err)
        self._worker.start()

    def _on_llm_done(self, reply: str) -> None:
        if self._pending_user_text is not None:
            self._history.append(("user", self._pending_user_text))
            self._pending_user_text = None
        self._history.append(("assistant", reply))
        self._trim_history()
        self._append_bubble("bot", reply)
        if self.pet is not None:
            self.pet.set_busy(None)
            self.pet.show_result(True)
        self._llm_settled()

    def _on_llm_fail(self, err: str) -> None:
        self._pending_user_text = None
        self._append_system("调用大模型失败：" + err)
        if self.pet is not None:
            self.pet.set_busy(None)
            self.pet.show_result(False)
        self._llm_settled()

    def _llm_settled(self) -> None:
        self._busy = False
        self.send_btn.setEnabled(True)
        self.input.setEnabled(True)
        self.send_btn.setText("发送")
        self.input.setFocus()

    def _trim_history(self) -> None:
        if len(self._history) > MAX_HISTORY_TURNS:
            self._history = self._history[-MAX_HISTORY_TURNS:]

    # ---------------- 富文本气泡 ----------------

    @staticmethod
    def _escape(text: str) -> str:
        return html.escape(text).replace("\n", "<br>")

    def _append_html(self, fragment: str) -> None:
        self.chat_view.append(fragment)
        sb = self.chat_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _append_bubble(self, who: str, text: str) -> None:
        esc = self._escape(text)
        ts = time.strftime("%H:%M")
        if who == "user":
            row = (
                '<table width="100%" cellspacing="0" cellpadding="8"><tr>'
                '<td width="20%"></td>'
                '<td bgcolor="#DCEBFF" style="border-radius:10px;">'
                f'<div style="color:#5B7AB8;font-size:8pt;margin-bottom:2px;">我 · {ts}</div>'
                f'<span style="color:#1B2430;">{esc}</span></td>'
                "</tr></table>"
            )
        else:
            row = (
                '<table width="100%" cellspacing="0" cellpadding="8"><tr>'
                '<td bgcolor="#FFFFFF" style="border-radius:10px;">'
                f'<div style="color:#4F8CFF;font-size:8pt;margin-bottom:2px;">PyDeskRobot · {ts}</div>'
                f'<span style="color:#24292F;">{esc}</span></td>'
                '<td width="20%"></td>'
                "</tr></table>"
            )
        self._append_html(row + "<br>")

    def _append_bot(self, text: str) -> None:
        self._append_bubble("bot", text)

    def _append_system(self, text: str) -> None:
        row = (
            '<table width="100%" cellspacing="0" cellpadding="1"><tr>'
            '<td align="center"><span style="color:#98A0A6;font-size:8pt;">'
            + self._escape(text) + "</span></td></tr></table>"
        )
        self._append_html(row)

    def clear_chat(self) -> None:
        self.chat_view.clear()
        self._history.clear()
        self._append_bot("对话已清空，我们继续吧 🙂")

    # ---------------- 进程操作 ----------------

    def _proc_activate_row(self, item, _col) -> None:
        """双击进程行：把该进程的控制台窗口切到前台。"""
        hwnd = item.data(0, Qt.UserRole + 1)
        if hwnd:
            activate_window(int(hwnd))

    def _proc_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        if item is None:
            return
        pid = item.data(1, Qt.UserRole)
        cmd = item.text(6)
        hwnd = item.data(0, Qt.UserRole + 1)
        menu = QMenu(self)
        act_kill = QAction(f"结束进程 (pid={pid})", menu)
        act_copy_cmd = QAction("复制命令行", menu)
        act_copy_pid = QAction("复制 PID", menu)
        act_open_dir = QAction("打开所在目录", menu)
        menu.addAction(act_kill)
        menu.addSeparator()
        menu.addAction(act_copy_cmd)
        menu.addAction(act_copy_pid)
        menu.addAction(act_open_dir)
        if hwnd:
            menu.addAction("打开进程窗口", lambda: activate_window(int(hwnd)))
        chosen = menu.exec(self.tree.viewport().mapToGlobal(pos))
        if chosen is act_kill:
            ok = QMessageBox.question(
                self, "结束进程",
                f"确定要结束进程 pid={pid} 吗？\n\n{cmd}",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if ok == QMessageBox.Yes:
                try:
                    psutil.Process(pid).terminate()
                    self._append_system(f"已请求结束进程 pid={pid}。")
                    QTimer.singleShot(500, self.monitor.refresh)
                except psutil.Error as e:
                    QMessageBox.warning(self, "失败", f"结束进程失败：{e}")
        elif chosen is act_copy_cmd:
            QApplication.clipboard().setText(cmd)
        elif chosen is act_copy_pid:
            QApplication.clipboard().setText(str(pid))
        elif chosen is act_open_dir:
            try:
                cwd_or_exe = psutil.Process(pid).cwd() or os.path.dirname(psutil.Process(pid).exe())
                if cwd_or_exe and os.path.isdir(cwd_or_exe):
                    os.startfile(cwd_or_exe)  # noqa: S606 本地目录
            except Exception as e:
                QMessageBox.warning(self, "失败", f"无法打开进程目录：{e}")

    # ---------------- 设置 / 退出 ----------------

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.cfg, self)
        if dlg.exec() != QDialog.Accepted:
            return
        self.cfg.update_from(dlg.cfg)
        self.cfg.save()
        self.monitor.setInterval(self.cfg.monitor_interval)
        self.engine = self._make_active_engine()
        self._append_system(
            "设置已保存：引擎 = " + self.cfg.llm_backend +
            ("，模型 = " + self.cfg.model if self.cfg.model else ""))
        self._update_status()

    # ---------------- 对话模式 ----------------

    def _make_active_engine(self):
        """按当前模式返回实际生效的引擎（autoclaw 模式不走引擎，走文件桥）。"""
        if (self.mode_store.mode == "custom"
                and self.cfg.llm_backend == "openai_compatible"):
            return OpenAICompatibleEngine(self.cfg)
        return EchoEngine()

    def set_mode(self, mode: str) -> None:
        if mode not in MODES or mode == self.mode_store.mode:
            return
        self.mode_store.set(mode)
        self.engine = self._make_active_engine()
        for m, a in self._mode_actions.items():
            a.setChecked(m == mode)
        for m, a in getattr(self, "_tray_mode_actions", {}).items():
            a.setChecked(m == mode)
        if hasattr(self, "mode_combo"):
            idx = self.mode_combo.findData(mode)
            if idx >= 0 and self.mode_combo.currentIndex() != idx:
                self.mode_combo.blockSignals(True)
                self.mode_combo.setCurrentIndex(idx)
                self.mode_combo.blockSignals(False)
        msg = "对话模式已切换：" + MODE_NAMES[mode]
        if mode == "custom" and self.cfg.llm_backend != "openai_compatible":
            msg += "（提示：请先到 设置 里选择 OpenAI 兼容 API 并填写地址与模型）"
        elif mode == "custom" and not self.cfg.api_base:
            msg += "（提示：请先到 设置 里填写 API 地址与模型）"
        elif mode == "autoclaw":
            msg += "（你说的每句话都会转给 AutoClaw，回复会自动回到这里）"
        self._append_system(msg)
        self._update_status()
        if self.pet is not None:
            self.pet.sync_mode_ui()

    def _on_claw_reply(self, text: str) -> None:
        """AutoClaw 的回复到达（文件桥回调）。"""
        if self._claw_user is not None:
            # 来自宠物的发言：一次性把双方内容同步进主窗口
            self.relay_pet_chat(self._claw_user, text)
            self._claw_user = None
        else:
            self._append_bubble("bot", text)
            self._history.append(("assistant", text))
            self._trim_history()
        if self.pet is not None:
            self.pet.on_claw_reply(text)

    # ---------------- 桌面宠物 ----------------

    def relay_pet_chat(self, user_text: str, reply: str) -> None:
        """宠物里聊的内容同步进主窗口记录，保持两处上下文一致。"""
        self._history.append(("user", user_text))
        self._history.append(("assistant", reply))
        self._trim_history()
        self._append_bubble("user", user_text)
        self._append_bubble("bot", reply)

    def toggle_pet(self) -> None:
        self.set_pet_visible(not self.pet_prefs.enabled)

    def set_pet_visible(self, visible: bool) -> None:
        self.pet_prefs.enabled = bool(visible)
        self.pet_prefs.save()
        if visible and self.pet is None:
            self.pet = PetWindow(self)
        if visible:
            self.pet.show()
        elif self.pet is not None:
            self.pet.hide()
        if hasattr(self, "_act_pet"):
            self._act_pet.setChecked(bool(visible))
        if getattr(self, "_tray_act_pet", None) is not None:
            self._tray_act_pet.setChecked(bool(visible))
        if hasattr(self, "_pet_toggle_btn"):
            self._pet_toggle_btn.setText("隐藏宠物" if visible else "显示宠物")
        self._append_system("桌面宠物已" + ("显示" if visible else "隐藏") + "。")

    # ---------------- 文件夹快速访问 ----------------

    def _build_folder_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 4, 0, 0)
        v.setSpacing(6)

        bar1 = QHBoxLayout()
        bar1.addWidget(QLabel("排序:"))
        self.folder_mode = QComboBox()
        for mid, label in (("smart", "智能排序"), ("today", "今日"), ("week", "本周"),
                           ("month", "本月"), ("total", "总计"), ("recent", "最近访问"),
                           ("manual", "手动拖动")):
            self.folder_mode.addItem(label, mid)
        self.folder_mode.setCurrentIndex(max(0, self.folder_mode.findData(
            self.folder_store.order_mode)))
        self.folder_mode.currentIndexChanged.connect(self._folder_mode_changed)
        bar1.addWidget(self.folder_mode)
        self.folder_search = QLineEdit()
        self.folder_search.setPlaceholderText("搜索文件夹名称或路径…")
        self.folder_search.setClearButtonEnabled(True)
        self.folder_search.textChanged.connect(self._filter_folders)
        bar1.addWidget(self.folder_search, 1)
        v.addLayout(bar1)

        bar2 = FlowLayout(spacing=6)
        self._import_recent_btn = None
        for text, slot in (("打开", self._folder_open_selected),
                           ("添加…", self._folder_add_dialog),
                           ("从最近使用导入", self._folder_import_recent),
                           ("置顶★", self._folder_toggle_pin),
                           ("移除", self._folder_remove_selected)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            if text == "从最近使用导入":
                self._import_recent_btn = b
            bar2.addWidget(b)
        v.addLayout(bar2)

        self.folder_tree = FolderTree()
        self.folder_tree.setHeaderLabels(
            ["名称", "今日", "本周", "本月", "总计", "最近访问", "路径"])
        self.folder_tree.setRootIsDecorated(False)
        self.folder_tree.setAlternatingRowColors(True)
        self.folder_tree.setSortingEnabled(False)
        self.folder_tree.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove
            if self.folder_store.order_mode == "manual"
            else QAbstractItemView.DragDropMode.NoDragDrop)
        header = self.folder_tree.header()
        header.setSectionResizeMode(6, QHeaderView.Stretch)
        for col, wdt in ((0, 160), (1, 54), (2, 58), (3, 58), (4, 56), (5, 110)):
            header.resizeSection(col, wdt)
        self.folder_tree.itemDoubleClicked.connect(
            lambda item, _col: self.folder_store.open(item.data(0, Qt.UserRole)))
        self.folder_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.folder_tree.customContextMenuRequested.connect(self._folder_context_menu)
        self.folder_tree.orderDropped.connect(self._folder_persist_order)
        v.addWidget(self.folder_tree, 1)

        self.folder_hint = QLabel("")
        self.folder_hint.setStyleSheet("color:#888888;font-size:12px;")
        self.folder_hint.setWordWrap(True)
        v.addWidget(self.folder_hint)
        self._folder_refresh()
        return w

    # ---------------- 窗口记忆 ----------------

    def _schedule_ui_save(self) -> None:
        timer = getattr(self, "_ui_save_timer", None)
        if timer is not None:
            timer.start()

    def _save_ui_state(self) -> None:
        if not hasattr(self, "ui_state") or not hasattr(self, "tabs"):
            return
        self.ui_state.capture(self)
        self.ui_state.save()

    def resizeEvent(self, event) -> None:  # noqa: N802
        self._schedule_ui_save()
        super().resizeEvent(event)

    def moveEvent(self, event) -> None:  # noqa: N802
        self._schedule_ui_save()
        super().moveEvent(event)

    def _restore_ui(self) -> None:
        st = self.ui_state
        geo_ok = False
        if st.w and st.h:
            self.resize(int(st.w), int(st.h))
            geo_ok = True
        if st.x is not None and st.y is not None:
            self.move(int(st.x), int(st.y))
            geo_ok = True
        screen = QApplication.screenAt(self.geometry().center())
        avail = (screen.availableGeometry() if screen
                 else QApplication.primaryScreen().availableGeometry())
        if geo_ok:
            g = self.geometry()
            if (not avail.intersects(g) or g.width() > avail.width() + 60
                    or g.height() > avail.height() + 60):
                self.resize(min(1160, avail.width() - 40), min(760, avail.height() - 40))
                self.move(avail.x() + 40, avail.y() + 40)
        if 0 <= st.tab < self.tabs.count():
            self.tabs.setCurrentIndex(st.tab)
        if st.splitter:
            try:
                self.splitter.setSizes([int(x) for x in st.splitter])
            except Exception:
                pass
        if st.maximized:
            self.setWindowState(self.windowState() | Qt.WindowMaximized)

    def _on_tab_changed(self, idx: int) -> None:
        self._schedule_ui_save()
        self._sync_nav_selection(idx)
        if idx == 2 and not self._history_loaded:
            self._history_loaded = True
            QTimer.singleShot(50, self._claude_refresh_history)

    def _folder_refresh(self) -> None:
        items = self.folder_store.items_sorted()
        self.folder_tree.clear()
        for it in items:
            c = it.get("counts", {})
            last = it.get("last_open") or c.get("last_open", 0.0)
            last_txt = time.strftime("%m-%d %H:%M", time.localtime(last)) if last else "—"
            path = it.get("path", "")
            exists = os.path.isdir(path) if path else False
            item = QTreeWidgetItem([
                ("★ " if it.get("pinned") else "") + it.get("name", ""),
                str(c.get(_dkey(), 0)), str(c.get(_wkey(), 0)), str(c.get(_mkey(), 0)),
                str(c.get("total", 0)), last_txt, path])
            item.setData(0, Qt.UserRole, path)
            item.setToolTip(6, path if exists else f"{path}（目录不存在）")
            if not exists:
                item.setForeground(0, QColor("#98A0A6"))
                item.setForeground(6, QColor("#98A0A6"))
            self.folder_tree.addTopLevelItem(item)
        self._filter_folders()
        today_total = sum(it.get("counts", {}).get(_dkey(), 0) for it in items)
        drag_tip = "当前可拖动行调整顺序" if self.folder_store.order_mode == "manual" else "切到「手动拖动」可调序"
        self.folder_hint.setText(
            f"共 {len(items)} 个文件夹 · 今日合计打开 {today_total} 次 · 双击打开 · "
            f"{drag_tip} · 数据存 folders.json")

    def _filter_folders(self) -> None:
        if not hasattr(self, "folder_search"):
            return
        kw = self.folder_search.text().strip().lower()
        for i in range(self.folder_tree.topLevelItemCount()):
            it = self.folder_tree.topLevelItem(i)
            if not kw:
                it.setHidden(False)
                continue
            hay = (it.text(0) + " " + it.text(6)).lower()
            it.setHidden(kw not in hay)

    def _folder_selected_path(self) -> Optional[str]:
        it = self.folder_tree.currentItem()
        return it.data(0, Qt.UserRole) if it else None

    def _folder_open_selected(self) -> None:
        path = self._folder_selected_path()
        if path:
            self.folder_store.open(path)

    def _folder_add_dialog(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择要添加的文件夹")
        if path:
            self.folder_store.add(path, "manual")
            self._folder_refresh()

    def _folder_remove_selected(self) -> None:
        path = self._folder_selected_path()
        if path:
            self.folder_store.remove(path)

    def _folder_toggle_pin(self) -> None:
        path = self._folder_selected_path()
        if not path:
            return
        it = self.folder_store._find(path)
        if it:
            self.folder_store.set_pinned(path, not it.get("pinned"))

    def _folder_import_recent(self) -> None:
        if self._import_recent_btn is not None:
            self._import_recent_btn.setEnabled(False)
            self._import_recent_btn.setText("扫描中…")

        def _done(dirs: list) -> None:
            try:
                self.recent_watcher.poll_finished.disconnect(_done)
            except Exception:
                pass
            if self._import_recent_btn is not None:
                self._import_recent_btn.setEnabled(True)
                self._import_recent_btn.setText("从最近使用导入")
            self._folder_refresh()
            uniq = {p.lower() for p in dirs}
            self._append_system(
                f"已扫描「最近使用」：识别 {len(dirs)} 次文件夹访问（{len(uniq)} 个不同文件夹），计数已并入。")

        self.recent_watcher.poll_finished.connect(_done)
        self.recent_watcher.poll_async(force=True)

    def _folder_mode_changed(self, _i: int) -> None:
        mode = self.folder_mode.currentData()
        self.folder_store.set_order_mode(mode)
        self.folder_tree.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove
            if mode == "manual" else QAbstractItemView.DragDropMode.NoDragDrop)
        self._folder_refresh()

    def _folder_persist_order(self) -> None:
        if self.folder_store.order_mode != "manual":
            return
        if hasattr(self, "folder_search") and self.folder_search.text().strip():
            return
        paths = [self.folder_tree.topLevelItem(i).data(0, Qt.UserRole)
                 for i in range(self.folder_tree.topLevelItemCount())]
        self.folder_store.set_order([p for p in paths if p])

    def _folder_context_menu(self, pos) -> None:
        item = self.folder_tree.itemAt(pos)
        menu = QMenu(self)
        if item:
            path = item.data(0, Qt.UserRole)
            it = self.folder_store._find(path)
            pinned = bool(it and it.get("pinned"))
            menu.addAction("打开", lambda: self.folder_store.open(path))
            menu.addAction(("取消置顶" if pinned else "置顶★"),
                           lambda: self.folder_store.set_pinned(path, not pinned))
            menu.addAction("复制路径", lambda: QApplication.clipboard().setText(path))
            menu.addSeparator()
            menu.addAction("移除", lambda: self.folder_store.remove(path))
            menu.addSeparator()
        menu.addAction("从最近使用导入", self._folder_import_recent)
        menu.exec(self.folder_tree.viewport().mapToGlobal(pos))

    def _on_recent_folders(self, paths: list) -> None:
        for pth in paths:
            self.folder_store.bump_recent(pth)

    # ---------------- Claude / Codex 窗口 ----------------

    def _build_claude_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 4, 0, 0)
        v.setSpacing(6)

        bar = FlowLayout(spacing=6)
        b_refresh = QPushButton("刷新")
        b_refresh.clicked.connect(lambda: self._claude_refresh())
        b_active = QPushButton("激活选中")
        b_active.clicked.connect(self._claude_activate_selected)
        b_launch = QPushButton("启动程序")
        b_launch.clicked.connect(self._claude_launch)
        b_reopen = QPushButton("一键重开会话")
        b_reopen.clicked.connect(self._claude_reopen_sessions)
        bar.addWidget(b_refresh)
        bar.addWidget(b_active)
        bar.addWidget(b_launch)
        bar.addWidget(b_reopen)
        v.addLayout(bar)

        kw_row = QHBoxLayout()
        kw_row.addWidget(QLabel("窗口关键词:"))
        self.claude_kw = QLineEdit(", ".join(self.apps_cfg.keywords))
        kw_row.addWidget(self.claude_kw, 1)
        b_kw = QPushButton("应用")
        b_kw.clicked.connect(self._claude_apply_keywords)
        kw_row.addWidget(b_kw)
        self.claude_search = QLineEdit()
        self.claude_search.setPlaceholderText("筛选窗口 / 历史会话…")
        self.claude_search.setClearButtonEnabled(True)
        self.claude_search.setMaximumWidth(200)
        self.claude_search.textChanged.connect(self._filter_claude)
        kw_row.addWidget(self.claude_search)
        v.addLayout(kw_row)

        self.claude_tree = QTreeWidget()
        self.claude_tree.setHeaderLabels(["窗口标题", "进程", "PID", "状态"])
        self.claude_tree.setRootIsDecorated(False)
        self.claude_tree.setAlternatingRowColors(True)
        header = self.claude_tree.header()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col, wdt in ((1, 110), (2, 70), (3, 70)):
            header.resizeSection(col, wdt)
        self.claude_tree.itemDoubleClicked.connect(
            lambda item, _col: self._claude_activate(item.data(0, Qt.UserRole)))
        self.claude_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.claude_tree.customContextMenuRequested.connect(self._claude_context_menu)
        v.addWidget(self.claude_tree, 1)

        hist_label = QLabel("── 历史会话（含已关闭 · 双击恢复打开）")
        hist_label.setStyleSheet("color:#555555;font-size:12px;")
        v.addWidget(hist_label)
        bar3 = QHBoxLayout()
        b_hist = QPushButton("刷新历史会话")
        b_hist.clicked.connect(self._claude_refresh_history)
        bar3.addWidget(b_hist)
        bar3.addStretch(1)
        v.addLayout(bar3)

        self.history_tree = QTreeWidget()
        self.history_tree.setHeaderLabels(
            ["标题（首条消息）", "会话ID", "项目", "最后活跃", "大小KB"])
        self.history_tree.setRootIsDecorated(False)
        self.history_tree.setAlternatingRowColors(True)
        h2 = self.history_tree.header()
        h2.setSectionResizeMode(0, QHeaderView.Stretch)
        for col, wdt in ((1, 90), (2, 150), (3, 90), (4, 56)):
            h2.resizeSection(col, wdt)
        self.history_tree.itemDoubleClicked.connect(self._history_resume)
        self.history_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.history_tree.customContextMenuRequested.connect(self._history_context_menu)
        v.addWidget(self.history_tree, 1)

        self.claude_hint = QLabel("")
        self.claude_hint.setStyleSheet("color:#888888;font-size:12px;")
        self.claude_hint.setWordWrap(True)
        v.addWidget(self.claude_hint)
        self._claude_refresh()
        return w

    def _claude_refresh(self) -> list[dict]:
        wins = self.app_watcher.refresh()
        self._rebuild_claude_tree(wins)
        return wins

    def _rebuild_claude_tree(self, wins: list[dict]) -> None:
        self.claude_tree.clear()
        for i, winfo in enumerate(wins, 1):
            item = QTreeWidgetItem([
                f"{i}. {winfo['title']}", winfo["process"], str(winfo["pid"]),
                "最小化" if winfo["minimized"] else "正常"])
            item.setData(0, Qt.UserRole, winfo["hwnd"])
            item.setToolTip(0, winfo["title"])
            self.claude_tree.addTopLevelItem(item)
        self._filter_claude()
        self.claude_hint.setText(
            f"检测到 {len(wins)} 个窗口（✳ 标记 = Claude Code 会话）· 双击或「激活选中」切换 · "
            "「启动程序」/「一键重开会话」")

    def _claude_refresh_history(self) -> None:
        self._history_loaded = True
        sessions = list_claude_sessions(120)
        self.history_tree.clear()
        now = time.time()
        for s in sessions:
            running = now - s["mtime"] < 120
            item = QTreeWidgetItem([
                ("● 运行中 " if running else "") + s["title"],
                s["sid"][:12], s["project"], s["mtime_text"],
                f"{s['size'] / 1024:.0f}"])
            item.setData(0, Qt.UserRole, s)
            item.setToolTip(0, s["title"])
            self.history_tree.addTopLevelItem(item)
        self._filter_claude()

    def _filter_claude(self) -> None:
        if not hasattr(self, "claude_search"):
            return
        kw = self.claude_search.text().strip().lower()
        for tree in (self.claude_tree, self.history_tree):
            for i in range(tree.topLevelItemCount()):
                it = tree.topLevelItem(i)
                if not kw:
                    it.setHidden(False)
                    continue
                hay = " ".join(it.text(c) for c in range(tree.columnCount())).lower()
                it.setHidden(kw not in hay)

    def _claude_context_menu(self, pos) -> None:
        item = self.claude_tree.itemAt(pos)
        if not item:
            return
        hwnd = item.data(0, Qt.UserRole)
        menu = QMenu(self)
        menu.addAction("激活窗口", lambda: self._claude_activate(hwnd))
        menu.addAction("复制窗口标题", lambda: QApplication.clipboard().setText(item.text(0)))
        menu.addAction("复制 PID", lambda: QApplication.clipboard().setText(item.text(2)))
        menu.exec(self.claude_tree.viewport().mapToGlobal(pos))

    def _history_context_menu(self, pos) -> None:
        item = self.history_tree.itemAt(pos)
        if not item:
            return
        s = item.data(0, Qt.UserRole)
        if not s:
            return
        menu = QMenu(self)
        menu.addAction("恢复此会话", lambda: self._history_resume(item, 0))
        menu.addAction("复制会话 ID", lambda: QApplication.clipboard().setText(s["sid"]))
        menu.addAction("复制会话标题", lambda: QApplication.clipboard().setText(s["title"]))
        menu.exec(self.history_tree.viewport().mapToGlobal(pos))

    def _history_resume(self, item, _col) -> None:
        s = item.data(0, Qt.UserRole)
        if not s:
            return
        if resume_claude_session(s["sid"], s["title"]):
            self._append_system(f"正在恢复会话 {s['sid'][:8]}（{s['title'][:40]}）")
            self._claude_refresh()
        else:
            self._append_system("未找到 resume_session.ps1，无法恢复会话。")

    def _claude_activate_selected(self) -> None:
        it = self.claude_tree.currentItem()
        if it:
            activate_window(it.data(0, Qt.UserRole))
            return
        hit = self.history_tree.currentItem()
        if hit:
            self._history_resume(hit, 0)
            return
        self._append_system("请先在列表中选中一项（窗口或历史会话）。")

    def _claude_activate(self, hwnd) -> None:
        activate_window(int(hwnd))

    def _claude_launch(self) -> None:
        """已有窗口 → 激活最前面的；否则按 记忆路径 → 常见位置 → 商店 URI 启动。"""
        if self._app_windows:
            self._claude_activate(self._app_windows[0]["hwnd"])
            return
        launched = False
        if self.apps_cfg.claude_path:
            launched = launch_program(self.apps_cfg.claude_path)
        if not launched:
            exe = find_installed_program()
            if exe:
                launched = launch_program(exe)
        if not launched and self.apps_cfg.codex_launch:
            try:
                os.startfile(self.apps_cfg.codex_launch)  # noqa: S606 商店应用
                launched = True
            except OSError:
                launched = False
        if launched:
            self._append_system("已启动程序，窗口出现后会自动显示在这里。")
            self._claude_refresh()
            return
        path, _f = QFileDialog.getOpenFileName(
            self, "选择 Claude/DSH 主程序", "", "程序 (*.exe)")
        if path:
            self.apps_cfg.claude_path = path
            self.apps_cfg.save()
            self._append_system("已记录程序路径，下次可直接启动。")
            launch_program(path)

    def _claude_reopen_sessions(self) -> None:
        """一键重开全部 Claude Code 会话（调用 .claude/tools 里的重开脚本）。"""
        bat = self.apps_cfg.sessions_bat
        if bat and os.path.isfile(bat):
            os.startfile(bat)  # noqa: S606 脚本自己会逐个拉起会话窗口
            self._append_system("已发起全部 Claude Code 会话窗口重开，稍等窗口逐个弹出。")
            QTimer.singleShot(8000, self._claude_refresh)
        else:
            self._append_system("未找到会话重开脚本：" + (bat or "未配置"))

    def _claude_apply_keywords(self) -> None:
        kws = [k.strip() for k in self.claude_kw.text().split(",") if k.strip()]
        if not kws:
            self._append_system("关键词不能为空。")
            return
        self.apps_cfg.keywords = kws
        self.apps_cfg.save()
        self.app_watcher.keywords = kws
        self._claude_refresh()

    def _on_app_windows(self, wins: list) -> None:
        self._app_windows = wins
        self._rebuild_claude_tree(wins)

    def _folder_intent(self, text: str) -> Optional[str]:
        store = self.folder_store
        items = store.items_sorted()
        if "主窗口" in text or "设置" in text:
            return None
        if re.search(r"(排行|统计|最多|哪些|列表)", text):
            if not items:
                return ("文件夹列表是空的：右侧「文件夹」标签 → 从最近使用导入，"
                        "一键导入你最近用过的文件夹。")
            lines = ["📂 文件夹访问排行："]
            for i, it in enumerate(items[:10], 1):
                c = it.get("counts", {})
                lines.append(
                    f"{i}. {it.get('name')} — 今日 {c.get(_dkey(), 0)} / 本周 {c.get(_wkey(), 0)}"
                    f" / 本月 {c.get(_mkey(), 0)} / 总计 {c.get('total', 0)}")
            return "\n".join(lines)
        m = re.search(r"(?:打开|开启)\s*[:：]?\s*(.+)", text.strip())
        if m:
            name = re.sub(r"(文件夹|目录)$", "", m.group(1)).strip().strip('"“”「」')
            if not name:
                return "文件夹面板在右侧「文件夹」标签～"
            for it in items:
                if name in it.get("name", "") or name.lower() in it.get("path", "").lower():
                    if not store.open(it.get("path")):
                        return f"无法打开「{it.get('name')}」：目录可能已被移动或删除（{it.get('path')}）。"
                    c = it.get("counts", {})
                    return (f"已打开「{it.get('name')}」📂 "
                            f"（今日 {c.get(_dkey(), 0)} 次 / 总计 {c.get('total', 0)} 次）")
            return (f"没找到「{name}」。可在右侧「文件夹」标签添加，"
                    f"或点「从最近使用导入」把最近用过的都导进来。")
        return None

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_ui_state()
        if self._really_quit or self.tray is None:
            self.monitor.stop()
            self.quota_store.stop()
            self.recent_watcher.stop()
            self.app_watcher.stop()
            if hasattr(self, "_folder_timer"):
                self._folder_timer.stop()
            if self._worker is not None and self._worker.isRunning():
                self._worker.quit()
                self._worker.wait(1200)
            event.accept()
            return
        # 关闭窗口 = 缩到托盘，继续监控；宠物不受影响，继续留在桌面
        event.ignore()
        self.hide()
        if not getattr(self, "_tray_tip_shown", False):
            self._tray_tip_shown = True
            self.tray.showMessage(
                "PyDeskRobot 仍在运行",
                "已最小化到系统托盘，继续监控 Python 进程。右键托盘图标可选择退出。",
                QSystemTrayIcon.Information, 4000)

    def quit_app(self) -> None:
        self._really_quit = True
        if self.pet is not None:
            self.pet.close()   # 会记住宠物位置
        if self.tray is not None:
            self.tray.hide()
        self.close()
