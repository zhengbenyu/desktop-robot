"""桌面宠物窗口：透明、置顶、可拖动的小机器人。

- 会眨眼、眼神跟随鼠标、悬浮呼吸、随机小跳
- Python 进程启动/退出时跳起来提醒（消息进入聊天面板）
- 单击机器人展开聊天面板：带滚动条的历史记录 + 底部输入框
- 右键菜单：对话模式 / 打开主窗口 / 隐藏 / 退出

宠物偏好（开关、屏幕位置）独立存放在同目录 pet.json。
"""
from __future__ import annotations

import html
import json
import math
import random
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush, QColor, QCursor, QFont, QLinearGradient, QPainter, QPen,
    QPixmap, QTransform,
)
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton,
    QTextBrowser, QVBoxLayout, QWidget,
)

from chat_engine import build_context_block, build_user_message
from config import app_dir
from llm_worker import LlmWorker
from monitor import ProcInfo

# 基础设计坐标：脚底中心在 (CX, GROUND)
W, H = 320, 560
GROUND = 536.0
CX = W / 2.0
PANEL_W, PANEL_H = 304, 392

PANEL_CSS = """
#petPanel{
    background:#FFFFFF;
    border:1px solid #C8D3E3;
    border-radius:14px;
}
#petTopBar{
    background:#F4F7FC;
    border-bottom:1px solid #E5ECF6;
    border-top-left-radius:13px;
    border-top-right-radius:13px;
}
#petModeBtn{
    background:#E6F0FF;
    color:#2B65E3;
    border:1px solid #C9DDFD;
    border-radius:10px;
    padding:2px 8px;
    font-size:11px;
    font-weight:bold;
}
#petModeBtn:hover{background:#D5E6FF;}
#petMiniBtn{
    background:transparent;
    color:#5B6678;
    border:none;
    border-radius:6px;
    padding:2px 6px;
    font-size:12px;
}
#petMiniBtn:hover{background:#E3EAF4;color:#1F2329;}
QTextBrowser{background:transparent;border:none;font-size:13px;}
QLineEdit{
    background:#F4F6FA;
    border:1px solid #CFD8E6;
    border-radius:12px;
    padding:5px 10px;
    font-size:13px;
}
QLineEdit:focus{border-color:#4F8CFF;background:#FFFFFF;}
QPushButton#petSendBtn{
    background:#4F8CFF;
    color:white;
    border:none;
    border-radius:12px;
    padding:5px 12px;
    font-size:13px;
    font-weight:bold;
}
QPushButton#petSendBtn:hover{background:#3D7AE8;}
QPushButton#petSendBtn:disabled{background:#A9C6FF;}
"""


class PetPrefs:
    """宠物偏好：enabled / x / y / feet_x / feet_y / skin / scale，存 pet.json。"""

    def __init__(self) -> None:
        self.path = app_dir() / "pet.json"
        self.enabled: bool = True
        self.skin: str = "fish_hd"         # fish_hd = 丝滑版大肥鱼；fish = 表情包版；robot = 经典机器人
        self.hd_migrated: bool = False     # 旧版 skin=fish 一次性升级标记
        self.scale: float = 1.0            # 机器人形象缩放（0.3~2.2）
        self.x: Optional[int] = None
        self.y: Optional[int] = None
        self.feet_x: Optional[float] = None
        self.feet_y: Optional[float] = None
        self._load()

    def _load(self) -> None:
        try:
            if self.path.exists():
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self.enabled = bool(data.get("enabled", True))
                self.x = data.get("x")
                self.y = data.get("y")
                fx, fy = data.get("feet_x"), data.get("feet_y")
                if isinstance(fx, (int, float)) and isinstance(fy, (int, float)):
                    self.feet_x = float(fx)
                    self.feet_y = float(fy)
                s = data.get("skin")
                if s in ("fish_hd", "gpt", "fish", "robot"):
                    self.skin = s
                self.hd_migrated = bool(data.get("hd_migrated", False))
                sc = data.get("scale")
                if isinstance(sc, (int, float)) and 0.3 <= float(sc) <= 2.2:
                    self.scale = float(sc)
                # 兼容旧版未记录 feet_x/feet_y 的配置，按旧窗口规则换算脚底坐标
                if self.feet_x is None and self.x is not None and self.y is not None:
                    old_w = max(W, math.ceil(W * self.scale))
                    old_h = max(414, math.ceil(H * self.scale))
                    self.feet_x = float(self.x) + old_w / 2.0
                    self.feet_y = float(self.y) + old_h - 24.0 * self.scale
        except Exception:
            pass

    def save(self) -> None:
        try:
            self.path.write_text(
                json.dumps({
                    "enabled": self.enabled,
                    "x": self.x,
                    "y": self.y,
                    "feet_x": round(self.feet_x, 1) if self.feet_x is not None else None,
                    "feet_y": round(self.feet_y, 1) if self.feet_y is not None else None,
                    "skin": self.skin,
                    "scale": round(self.scale, 3),
                    "hd_migrated": self.hd_migrated,
                }),
                encoding="utf-8")
        except Exception:
            pass


class PetWindow(QWidget):
    def __init__(self, main_win) -> None:
        super().__init__(
            None,
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.win = main_win
        self.prefs: PetPrefs = main_win.pet_prefs
        self._scale = max(0.3, min(2.2, float(self.prefs.scale)))
        self._fish_w = 200.0
        self._fish_h = 180.0

        # ---- 聊天面板（真实控件，可滚动）----
        self.panel = QWidget(self)
        self.panel.setObjectName("petPanel")
        self.panel.setStyleSheet(PANEL_CSS)
        pv_outer = QVBoxLayout(self.panel)
        pv_outer.setContentsMargins(0, 0, 0, 0)
        pv_outer.setSpacing(0)

        top_bar = QWidget(self.panel)
        top_bar.setObjectName("petTopBar")
        tb_lay = QHBoxLayout(top_bar)
        tb_lay.setContentsMargins(10, 6, 8, 6)
        tb_lay.setSpacing(4)
        self._mode_btn = QPushButton(self._mode_btn_text(), top_bar)
        self._mode_btn.setObjectName("petModeBtn")
        self._mode_btn.setCursor(Qt.PointingHandCursor)
        self._mode_btn.setToolTip("点击切换对话模式")
        self._mode_btn.clicked.connect(self._cycle_mode)
        tb_lay.addWidget(self._mode_btn)
        tb_lay.addStretch(1)
        for txt, tip, slot in (
            ("主窗口", "打开主窗口", self.win.show_from_tray),
            ("清空", "清空面板记录", self._clear_chat),
            ("×", "收起面板 (Esc)", lambda: self.set_chat_mode(False)),
        ):
            mb = QPushButton(txt, top_bar)
            mb.setObjectName("petMiniBtn")
            mb.setCursor(Qt.PointingHandCursor)
            mb.setToolTip(tip)
            mb.clicked.connect(slot)
            tb_lay.addWidget(mb)
        pv_outer.addWidget(top_bar)

        body_box = QWidget(self.panel)
        pv = QVBoxLayout(body_box)
        pv.setContentsMargins(10, 8, 10, 10)
        pv.setSpacing(8)

        self.chat = QTextBrowser(body_box)
        self.chat.setOpenExternalLinks(False)
        self.chat.setReadOnly(True)
        pv.addWidget(self.chat, 1)

        # 等待指示器：三个点轮流亮起，跳动中
        self.status = QLabel(body_box)
        self.status.setStyleSheet("color:#7A8699;font-size:12px;")
        self.status.hide()
        self._status_base = ""
        self._status_frame = 0
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(350)
        self._status_timer.timeout.connect(self._tick_status)
        pv.addWidget(self.status)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.input = QLineEdit(body_box)
        self.input.setPlaceholderText("和我说点什么…（回车发送）")
        self.input.returnPressed.connect(self._send)
        self.input.installEventFilter(self)
        self.send_btn = QPushButton("发送", body_box)
        self.send_btn.setObjectName("petSendBtn")
        self.send_btn.setCursor(Qt.PointingHandCursor)
        self.send_btn.clicked.connect(self._send)
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn)
        pv.addLayout(row)
        pv_outer.addWidget(body_box, 1)
        self.panel.hide()

        # 滚轮缩放时的瞬时百分比提示
        self._zoom_badge = QLabel(self)
        self._zoom_badge.setAlignment(Qt.AlignCenter)
        self._zoom_badge.setStyleSheet(
            "background:rgba(31,35,41,200);color:#FFFFFF;"
            "border-radius:10px;padding:3px 9px;font-size:12px;font-weight:bold;")
        self._zoom_badge.hide()
        self._zoom_timer = QTimer(self)
        self._zoom_timer.setSingleShot(True)
        self._zoom_timer.setInterval(1000)
        self._zoom_timer.timeout.connect(self._zoom_badge.hide)

        # ---- 动画状态 ----
        self._jump_start = -1.0
        self._jump_dur = 0.55
        self._jump_amp = 24.0
        self._blink_until = 0.0
        self._next_blink = time.time() + random.uniform(1.5, 4.0)
        self._excited_until = 0.0
        self._think = False
        self._last_evt = 0.0
        self._greeted = False
        self._skin_accum = 0.0
        self._last_tick = time.time()
        self._worker: Optional[LlmWorker] = None
        self._claw_timer = QTimer(self)
        self._claw_timer.setSingleShot(True)
        self._claw_timer.timeout.connect(self._claw_timeout)
        self._moved = False
        self._press_gpos = None
        self._robot_rect = QRectF(0, 0, 140, 134)
        self._fish_rect = QRectF(0, 0, 260, 268)

        # ---- 皮肤（大肥鱼 / 经典机器人）----
        self._skin_frames: list[Path] = []
        self._skin_durs: list[int] = []
        self._sticker_sets: list[tuple[list[Path], list[int]]] = []
        self._sticker_set_idx = 0
        self._skin_frame = 0
        self._skin_cache: dict[Path, QPixmap] = {}
        self._emotion_map: dict[str, list[int]] = {}
        self._last_emotion_at = 0.0
        self._fixed_sticker = False
        self._fixed_number: Optional[int] = None
        self._disabled_numbers: set[int] = set()
        self._wanted_path = app_dir() / "assets" / "fish" / "wanted.json"
        self._wanted_timer = QTimer(self)
        self._wanted_timer.setInterval(2000)
        self._wanted_timer.timeout.connect(self._check_wanted)
        self._wanted_timer.start()
        # ---- 丝滑动作引擎（fish_hd）----
        self._resolved_skin = "robot"
        self._hd_clips: dict[str, dict] = {}
        self._action = "idle"
        self._action_once = False
        self._sticky_action: Optional[str] = None
        self._drag_anim = False
        # 旧版 skin=fish 一次性升级为丝滑版
        if not self.prefs.hd_migrated and self.prefs.skin == "fish":
            self.prefs.skin = "fish_hd"
            self.prefs.hd_migrated = True
        self._load_skin()

        # ---- 尺寸与位置：脚底锚定，默认屏幕右下角 ----
        self._feet_x = 0.0
        self._feet_y = 0.0
        self._sync_layout()
        self._place()
        self._sync_hit_rects()
        self._refresh_tooltip()

        # ---- 定时器 ----
        self._anim = QTimer(self)
        self._anim.setInterval(40)   # 25fps：丝滑与 CPU 占用的平衡点
        self._anim.timeout.connect(self._tick)
        self._anim.start()
        self._schedule_idle_hop()

        # ---- 监控事件反应 ----
        main_win.monitor.process_started.connect(self._on_started)
        main_win.monitor.process_exited.connect(self._on_exited)

    # ---------------- 大小缩放与动态布局 ----------------

    def _body_box(self) -> tuple[float, float]:
        """当前形象的逻辑包围宽高（稳定值，避免逐帧微变引起窗口抖动）。"""
        if self._resolved_skin == "robot":
            return (160.0, 154.0)
        return (220.0, 210.0)

    def _win_size(self) -> tuple[int, int]:
        """窗口尺寸：收起时贴合宠物本体，展开时向上延伸容纳聊天面板。"""
        s = self._scale
        bw, bh = self._body_box()
        pad_bottom = 22.0 * s
        robot_w = math.ceil((bw + 44.0) * s)
        robot_h = math.ceil((bh + 24.0) * s + pad_bottom)
        if self.panel.isVisible():
            return (max(PANEL_W + 16, robot_w), PANEL_H + 16 + max(110, robot_h))
        return (max(140, robot_w), max(120, robot_h))

    def _paint_transform(self) -> QTransform:
        """逻辑坐标 -> 窗口像素坐标变换，保证脚底中心锚定在窗口底部中心。"""
        s = self._scale
        pad_bottom = 22.0 * s
        xf = QTransform()
        xf.translate(self.width() / 2.0, self.height() - pad_bottom)
        xf.scale(s, s)
        xf.translate(-CX, -GROUND)
        return xf

    def _w_rect(self, r: QRectF) -> QRectF:
        """逻辑坐标矩形 → 窗口像素坐标矩形（命中测试 / 局部重绘用）。"""
        return self._paint_transform().mapRect(r)

    def _sync_hit_rects(self) -> None:
        if self._resolved_skin == "robot":
            self._robot_rect = self._w_rect(QRectF(CX - 70, GROUND - 138, 140, 140))
            self._fish_rect = self._w_rect(QRectF(CX - 110, GROUND - 190, 220, 215))
        else:
            fh = max(140.0, self._fish_h)
            fw = max(160.0, self._fish_w)
            self._robot_rect = self._w_rect(QRectF(CX - fw / 2 - 6, GROUND - fh - 6, fw + 12, fh + 12))
            self._fish_rect = self._w_rect(QRectF(CX - fw / 2 - 30, GROUND - fh - 48, fw + 60, fh + 74))

    def _sync_layout(self) -> None:
        """同步窗口尺寸、聊天面板位置与缩放浮标。"""
        w, h = self._win_size()
        self.setFixedSize(w, h)
        if self.panel.isVisible():
            px = int((w - PANEL_W) / 2)
            self.panel.setGeometry(px, 8, PANEL_W, PANEL_H)
        self._sync_hit_rects()

    def _apply_feet_pos(self) -> None:
        """按当前脚底锚点 (_feet_x, _feet_y) 摆放窗口并钳制到屏幕可见区。"""
        screen = QApplication.primaryScreen().availableGeometry()
        w, h = self.width(), self.height()
        pad_bottom = 22.0 * self._scale
        nx = int(round(self._feet_x - w / 2.0))
        ny = int(round(self._feet_y - (h - pad_bottom)))
        nx = max(screen.left(), min(nx, screen.right() - w + 1))
        ny = max(screen.top(), min(ny, screen.bottom() - h + 1))
        self.move(nx, ny)

    def _update_feet_from_pos(self) -> None:
        pad_bottom = 22.0 * self._scale
        self._feet_x = self.x() + self.width() / 2.0
        self._feet_y = self.y() + self.height() - pad_bottom

    def _show_zoom_badge(self) -> None:
        pct = int(round(self._scale * 100))
        self._zoom_badge.setText(f"{pct}%")
        self._zoom_badge.adjustSize()
        bx = int((self.width() - self._zoom_badge.width()) / 2)
        by = int(max(6, self._robot_rect.top() - self._zoom_badge.height() - 6))
        self._zoom_badge.move(bx, by)
        self._zoom_badge.show()
        self._zoom_badge.raise_()
        self._zoom_timer.start()

    def set_scale(self, s: float) -> None:
        """调整机器人大小（0.3~2.2），脚底位置保持不动。"""
        s = max(0.3, min(2.2, float(s)))
        if abs(s - self._scale) < 0.005:
            return
        self._update_feet_from_pos()
        self._scale = s
        self.prefs.scale = s
        self._sync_layout()
        self._apply_feet_pos()
        self.remember_position()
        self._refresh_tooltip()
        self._show_zoom_badge()
        self.update()

    def wheelEvent(self, e) -> None:  # noqa: N802
        """在机器人区域滚动滚轮：微调大小（聊天面板内滚动不受影响）。"""
        if self.panel.isVisible() and self.panel.geometry().contains(e.position().toPoint()):
            e.ignore()
            return
        d = e.angleDelta().y()
        if d:
            self.set_scale(self._scale + (0.05 if d > 0 else -0.05))
            e.accept()

    def _place(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        w, h = self.width(), self.height()
        pad_bottom = 22.0 * self._scale
        if self.prefs.feet_x is not None and self.prefs.feet_y is not None:
            self._feet_x = float(self.prefs.feet_x)
            self._feet_y = float(self.prefs.feet_y)
        else:
            self._feet_x = float(screen.right() - w / 2.0 - 40)
            self._feet_y = float(screen.bottom() - pad_bottom - 50)
        self._apply_feet_pos()
        self._update_feet_from_pos()

    def remember_position(self) -> None:
        self._update_feet_from_pos()
        self.prefs.x, self.prefs.y = self.x(), self.y()
        self.prefs.feet_x, self.prefs.feet_y = self._feet_x, self._feet_y
        self.prefs.save()

    # ---------------- 聊天面板内容 ----------------

    @staticmethod
    def _esc(text: str) -> str:
        return html.escape(text).replace("\n", "<br>")

    def _append_html(self, fragment: str) -> None:
        self.chat.append(fragment)
        sb = self.chat.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _bot_row(self, text: str) -> None:
        self._append_html(
            '<table width="100%" cellspacing="0" cellpadding="6"><tr>'
            '<td bgcolor="#F0F5FD"><span style="color:#24292F;">'
            + self._esc(text) + "</span></td></tr></table><br>")

    def _user_row(self, text: str) -> None:
        self._append_html(
            '<table width="100%" cellspacing="0" cellpadding="6"><tr>'
            '<td width="16%"></td>'
            '<td bgcolor="#DCEBFF"><span style="color:#1B2430;">'
            + self._esc(text) + "</span></td></tr></table><br>")

    def _clear_chat(self) -> None:
        self.chat.clear()
        self._greeted = True
        self._bot_row("面板记录已清空，我们继续聊～")

    def _system_row(self, text: str) -> None:
        self._append_html(
            '<table width="100%" cellspacing="0" cellpadding="1"><tr>'
            '<td align="center"><span style="color:#98A0A6;font-size:8pt;">'
            + self._esc(text) + "</span></td></tr></table>")

    def _say(self, text: str) -> None:
        """机器人发言：进入聊天面板记录。"""
        self._bot_row(text)

    def _notify(self, text: str) -> None:
        """系统提醒：进入聊天面板记录。"""
        self._system_row(text)

    def _start_status(self, text: str) -> None:
        """显示跳动中的三点等待指示器。"""
        self._status_base = text
        self._status_frame = 0
        self._tick_status()
        self.status.show()
        self._status_timer.start()

    def _tick_status(self) -> None:
        self._status_frame += 1
        active = self._status_frame % 3
        dots = "".join(
            '<span style="color:#4F8CFF;font-weight:bold;">·</span>'
            if k == active else "·" for k in range(3))
        self.status.setText(self._status_base + "　" + dots)

    def _stop_status(self) -> None:
        self._status_timer.stop()
        self.status.hide()

    # ---------------- 动画循环 ----------------

    def _tick(self) -> None:
        if not self.isVisible():
            return                      # 隐藏时不做任何动画计算
        now = time.time()
        if now >= self._next_blink:
            self._blink_until = now + 0.13
            self._next_blink = now + random.uniform(2.2, 5.5)
        dt = (now - self._last_tick) * 1000.0
        self._last_tick = now
        self._skin_advance(max(0.0, min(200.0, dt)))
        # 自适应帧率：拖拽/面板开/一次性动作 25fps；普通闲置 12.5fps（呼吸是慢动作，足够顺滑）
        busy = (self.panel.isVisible() or self._sticky_action
                or self._excited_until > now or self._jump_start >= 0)
        want = 40 if busy else 80
        if self._anim.interval() != want:
            self._anim.setInterval(want)
        # 只重绘大肥鱼所在区域（避免整窗 320x560 半透明重绘）
        self.update(self._fish_rect.toRect())

    def _schedule_idle_hop(self) -> None:
        QTimer.singleShot(int(random.uniform(6000, 15000)), self._idle_hop)

    def _idle_hop(self) -> None:
        if self.isVisible():
            self.jump(0.45, random.uniform(8, 16))
            if (self.prefs.skin == "fish" and self._sticker_sets
                    and random.random() < 0.4):
                self.set_emotion("idle", force=True)
        self._schedule_idle_hop()

    def jump(self, dur: float = 0.55, amp: float = 24.0) -> None:
        self._jump_start = time.time()
        self._jump_dur = dur
        self._jump_amp = amp

    def _anim_state(self):
        """返回 (bob, squish, jump, excited)。"""
        now = time.time()
        bob = 4.0 * math.sin(now * 5.2)
        squish = math.sin(now * 5.2 + 1.1)
        jump = 0.0
        if self._jump_start >= 0:
            prog = (now - self._jump_start) / self._jump_dur
            if prog >= 1.0:
                self._jump_start = -1.0
            else:
                jump = math.sin(math.pi * prog) * self._jump_amp
        excited = now < self._excited_until
        return bob, squish, jump, excited

    # ---------------- 交互 ----------------

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self.input and event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Escape:
                self.set_chat_mode(False)
                return True
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.panel.isVisible() and self.panel.geometry().contains(event.position().toPoint()):
            return
        if event.button() == Qt.LeftButton:
            self._press_gpos = event.globalPosition().toPoint()
            self._moved = False

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if event.buttons() & Qt.LeftButton and self._press_gpos is not None:
            gpos = event.globalPosition().toPoint()
            delta = gpos - self._press_gpos
            if delta.manhattanLength() > 6:
                if not self._moved:
                    self._moved = True
                if self._hd_clips and self._sticky_action in (None, "dragging", "dragging_left"):
                    action = "dragging_left" if delta.x() < 0 and "dragging_left" in self._hd_clips else "dragging"
                    if self._sticky_action != action:
                        self.play_action(action, sticky=True)
                self._press_gpos = gpos
                self.move(self.pos() + delta)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.LeftButton:
            return
        moved = self._moved
        self._moved = False
        self._press_gpos = None
        if moved:
            screen = QApplication.primaryScreen().availableGeometry()
            x = max(screen.left(), min(self.x(), screen.right() - self.width() + 1))
            y = max(screen.top(), min(self.y(), screen.bottom() - self.height() + 1))
            self.move(x, y)
            self.remember_position()
            if self._sticky_action in ("dragging", "dragging_left"):
                self._sticky_action = None
                self.play_action("dragging_release", once=True)
            return
        if self._robot_rect.contains(event.position()):
            self.set_chat_mode(not self.panel.isVisible())

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if self.panel.isVisible() and self.panel.geometry().contains(event.position().toPoint()):
            return
        if self._robot_rect.contains(event.position()):
            self.win.show_from_tray()

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        from mode_store import MODES, MODE_NAMES
        menu = QMenu(self)
        skin_menu = menu.addMenu("形象")
        self._skin_menu_actions: dict[str, QAction] = {}
        for sid, label in (("fish_hd", "大肥鱼 · 丝滑版"), ("gpt", "Codex 蓝色机器人"),
                           ("fish", "大肥鱼 · 表情包"), ("robot", "经典机器人")):
            a = skin_menu.addAction(label)
            a.setCheckable(True)
            a.setChecked(self.prefs.skin == sid)
            a.triggered.connect(lambda _c=False, s=sid: self._set_skin(s))
            self._skin_menu_actions[sid] = a
        skin_menu.addSeparator()
        a_next = skin_menu.addAction("大肥鱼换一张", self.next_sticker)
        a_next.setEnabled(self.prefs.skin in ("fish", "fish_hd"))
        size_menu = skin_menu.addMenu("大小")
        for pct in (0.3, 0.4, 0.5, 0.7, 1.0, 1.3, 1.7, 2.0):
            a_sz = size_menu.addAction(f"{int(pct * 100)}%")
            a_sz.setCheckable(True)
            a_sz.setChecked(abs(self._scale - pct) < 0.02)
            a_sz.triggered.connect(lambda _c=False, v=pct: self.set_scale(v))
        hint = size_menu.addAction("滚轮悬停机器人可微调")
        hint.setEnabled(False)
        menu.addSeparator()
        mode_menu = menu.addMenu("对话模式")
        for m in MODES:
            a = mode_menu.addAction(MODE_NAMES[m])
            a.setCheckable(True)
            a.setChecked(self.win.mode_store.mode == m)
            a.triggered.connect(lambda _c=False, mm=m: self.win.set_mode(mm))
        mode_menu.addSeparator()
        mode_menu.addAction("在主窗口中设置…", self.win.show_from_tray)
        menu.addSeparator()
        menu.addAction("打开主窗口", self.win.show_from_tray)
        menu.addAction("查看 AI 额度", self._open_quota_page)
        menu.addAction("和它对话", lambda: self.set_chat_mode(True))
        menu.addSeparator()
        menu.addAction("隐藏宠物", lambda: self.win.set_pet_visible(False))
        menu.addAction("退出程序", self.win.quit_app)
        menu.exec(event.globalPos())

    def set_chat_mode(self, on: bool) -> None:
        was_on = self.panel.isVisible()
        if was_on != bool(on):
            self._update_feet_from_pos()
        if on:
            if not self._greeted:
                self._greeted = True
                self._bot_row("你好呀，我是 PyDeskRobot 🤖 消息记录都在这里，"
                              "可以滚动翻看。问我点什么～")
            self.panel.show()
            if was_on != bool(on):
                self._sync_layout()
                self._apply_feet_pos()
            self.input.setFocus()
            self.jump(0.4, 14)
        else:
            self.panel.hide()
            self.input.clear()
            if was_on != bool(on):
                self._sync_layout()
                self._apply_feet_pos()
        self.update()

    def _mode_btn_text(self) -> str:
        from mode_store import MODE_NAMES
        return "模式: " + MODE_NAMES.get(self.win.mode_store.mode, "Python 监控")

    def _cycle_mode(self) -> None:
        from mode_store import MODES
        cur = self.win.mode_store.mode
        nxt = MODES[(MODES.index(cur) + 1) % len(MODES)] if cur in MODES else MODES[0]
        self.win.set_mode(nxt)

    def sync_mode_ui(self) -> None:
        if hasattr(self, "_mode_btn"):
            self._mode_btn.setText(self._mode_btn_text())
        self._refresh_tooltip()
        self.update()

    def _open_quota_page(self) -> None:
        self.win.show_from_tray()
        if hasattr(self.win, "tabs") and self.win.tabs.count() >= 4:
            self.win.tabs.setCurrentIndex(3)

    def _refresh_tooltip(self) -> None:
        from mode_store import MODE_NAMES
        skin_name = {
            "fish_hd": "大肥鱼·丝滑版",
            "gpt": "Codex 蓝色机器人",
            "fish": "大肥鱼·表情包",
            "robot": "经典机器人",
        }.get(self._resolved_skin, self._resolved_skin)
        mode_name = MODE_NAMES.get(self.win.mode_store.mode, "")
        pct = int(round(self._scale * 100))
        quota_tip = ""
        qs = getattr(self.win, "quota_store", None)
        if qs is not None:
            quota_tip = "\n" + "\n".join(qs.summary_lines())
        self.setToolTip(
            f"PyDeskRobot · {skin_name} ({pct}%)\n"
            f"当前模式：{mode_name}{quota_tip}\n"
            "单击：聊天面板 · 双击：主窗口 · 滚轮：缩放 · 右键：菜单"
        )

    # ---------------- 事件反应 ----------------

    def _on_started(self, p: ProcInfo) -> None:
        # 首次快照的存量进程不算"新启动"
        if p.pid in self.win.initial_pids or not self.win._first_snapshot:
            return
        self._excited_until = time.time() + 1.3
        self.jump(0.55, 26)
        now = time.time()
        if now - self._last_evt < 2.0:
            return
        self._last_evt = now
        cmd = (p.cmdline or p.exe or "")[:60]
        self._notify("🟢 发现新的 Python 进程" + (f"：{cmd}" if cmd else "！"))

    def _on_exited(self, p: ProcInfo) -> None:
        now = time.time()
        if now - self._last_evt < 2.0:
            return
        self._last_evt = now
        self._notify(f"🔴 有 Python 进程退出了（pid={p.pid}）")

    # ---------------- 宠物对话 ----------------

    def mode_label(self) -> str:
        """肚皮小屏幕上显示的模式简称。"""
        from mode_store import MODE_NAMES
        name = MODE_NAMES[self.win.mode_store.mode]
        return {"Python 监控": "Py", "自主 AI 模型": "AI", "AutoClaw 机器人": "AC"}.get(name, "Py")

    def _send(self) -> None:
        text = self.input.text().strip()
        if not text or self._think:
            return
        self.input.clear()
        self._user_row(text)
        handled = self.win.local_intent(text)
        if handled is not None:
            self._say(handled)
            return
        procs = self.win.monitor.snapshot()
        events_text = self.win.event_log.recent_text(8)

        from chat_engine import EchoEngine

        if self.win.mode_store.mode == "autoclaw":
            # 转发给 AutoClaw（文件桥）；标记待回复的用户消息（回复到达时由 relay_pet_chat 统一记入历史）
            self.win._claw_user = text
            self._think = True
            self.send_btn.setEnabled(False)
            self._start_status("已发给 AutoClaw，回复中")
            if self._hd_clips:
                self.play_action("waiting", sticky=True)
            self.win.bridge.send(
                text, build_context_block(procs, events_text))
            self._claw_timer.start(60000)
            return

        if isinstance(self.win.engine, EchoEngine):
            if self.win.mode_store.mode == "custom":
                self._say("还没配置模型：右键→对话模式，或到主窗口设置里填 API～")
                return
            reply = self.win.engine.reply(text, procs, events_text)
            self._finish(text, reply)
            return

        self._think = True
        self.send_btn.setEnabled(False)
        self._start_status("模型回复中")
        if self._hd_clips:
            self.play_action("thinking", sticky=True)
        user_msg = build_user_message(text, build_context_block(procs, events_text))
        self._worker = LlmWorker(self.win.engine, list(self.win._history), user_msg, self)
        self._worker.done.connect(lambda r: self._finish(text, r))
        self._worker.fail.connect(self._on_fail)
        self._worker.start()

    def _finish(self, user_text: str, reply: str) -> None:
        self._think = False
        self.set_busy(None)
        self.show_result(True)
        self.win.relay_pet_chat(user_text, reply)
        self._say(reply)

    def _on_fail(self, err: str) -> None:
        self._think = False
        self.set_busy(None)
        self.show_result(False)
        self._say("调用大模型失败：" + err[:160])

    def _claw_timeout(self) -> None:
        """AutoClaw 模式等待超时：解除等待态并提示。"""
        if self._think:
            self._think = False
            self.set_busy(None)
            self.show_result(False)
            self._notify("⏳ AutoClaw 还没回。到 AutoClaw 对话里说一声，"
                         "它会把回复送到这里～")

    def on_claw_reply(self, text: str) -> None:
        """AutoClaw 的回复到达（由主窗口转发）。"""
        self._claw_timer.stop()
        self._think = False
        self.set_busy(None)
        self.show_result(True)
        self._excited_until = time.time() + 1.0
        self.jump(0.5, 22)
        if not self.panel.isVisible():
            self.set_chat_mode(True)
        self._say(text)

    # ---------------- 皮肤：大肥鱼 ----------------

    def _load_skin(self) -> None:
        """按设置加载皮肤：fish_hd（丝滑动作版）/ fish（表情包版）/ robot。"""
        self._hd_clips.clear()
        self._sticker_sets.clear()
        self._set_index_by_name = {}
        self._skin_frames = []
        self._skin_durs = []
        self._skin_cache.clear()
        self._sticky_action = None
        skin = self.prefs.skin
        if skin == "fish_hd":
            self._resolved_skin = "fish_hd" if self._load_action_skin(app_dir() / "assets" / "fish_hd") else "robot"
            if self._resolved_skin != "fish_hd":
                self._notify("⚠️ 丝滑版素材缺失，已回退经典机器人。")
            self.update()
            return
        if skin == "gpt":
            self._resolved_skin = "gpt" if self._load_gpt() else "robot"
            if self._resolved_skin != "gpt":
                self._notify("⚠️ GPT 形象素材缺失，已回退经典机器人。")
            self.update()
            return
        if skin == "fish":
            self._resolved_skin = "fish" if self._load_stickers() else "robot"
            if self._resolved_skin != "fish":
                self._notify("⚠️ 表情包素材缺失，已回退经典机器人。")
            self.update()
            return
        self._resolved_skin = "robot"
        self.update()

    def _load_gpt(self) -> bool:
        """优先加载官方 Codex 动画，保留旧静态素材作为回退。"""
        gdir = app_dir() / "assets" / "gpt_bot"
        if self._load_action_skin(gdir / "codex"):
            return True
        frames = sorted(p for p in gdir.glob("*.png") if p.stem.isdigit())
        if not frames:
            return False
        self._skin_frames = frames
        self._skin_durs = [1000] * len(frames)
        self._skin_frame = 0
        self._action = "idle"
        self._action_once = False
        return True

    def _load_stickers(self) -> bool:
        """扫描 assets/fish 下的表情帧目录（表情包皮肤）。"""
        assets = app_dir() / "assets" / "fish"
        disabled: set[int] = set()
        djson = assets / "disabled.json"
        if djson.exists():
            try:
                disabled = {int(x) for x in json.loads(
                    djson.read_text(encoding="utf-8-sig")).get("disabled", [])}
            except Exception:
                disabled = set()
        self._disabled_numbers = disabled
        ej = assets / "emotions.json"
        if ej.exists():
            try:
                raw = json.loads(ej.read_text(encoding="utf-8"))
                self._emotion_map = {
                    k: [int(x) for x in v]
                    for k, v in raw.items() if isinstance(v, list)
                }
            except Exception:
                self._emotion_map = {}
        if assets.exists():
            for d in sorted(p for p in assets.iterdir() if p.is_dir()):
                try:
                    if int(d.name) in disabled:
                        continue
                except ValueError:
                    pass
                frames = sorted(d.glob("*.png"))
                if not frames:
                    continue
                durations = [120] * len(frames)
                dj = d / "durations.json"
                if dj.exists():
                    try:
                        durations = json.loads(
                            dj.read_text(encoding="utf-8")).get("durations", durations)
                    except Exception:
                        pass
                if len(durations) < len(frames):
                    durations += [120] * (len(frames) - len(durations))
                self._sticker_sets.append((frames, durations))
        if not self._sticker_sets:
            return False
        self._set_index_by_name = {
            frames[0].parent.name: i
            for i, (frames, _d) in enumerate(self._sticker_sets)
        }
        self._sticker_set_idx = random.randrange(len(self._sticker_sets))
        self._apply_sticker_set()
        return bool(self._sticker_sets)

    def _apply_sticker_set(self) -> None:
        frames, durs = self._sticker_sets[self._sticker_set_idx]
        self._skin_frames = frames
        self._skin_durs = durs
        self._skin_frame = 0
        self._skin_accum = 0.0
        self._action_once = False
        self.update()

    def _skin_advance(self, dt_ms: float) -> None:
        """按经过的时间推进动画帧（不直接重绘，由主循环统一 update）。"""
        if len(self._skin_frames) < 2:
            return
        self._skin_accum += dt_ms
        n = len(self._skin_frames)
        guard = 0
        while guard <= n:
            guard += 1
            dur = self._skin_durs[self._skin_frame % len(self._skin_durs)] or 42
            if self._skin_accum < dur:
                return
            self._skin_accum -= dur
            self._skin_frame = (self._skin_frame + 1) % n
            if self._skin_frame == 0:
                if self._action_once:
                    self._start_current()
                    return
                if self._resolved_skin == "fish_hd" and self._action == "idle" and random.random() < 0.01:
                    self.play_action(random.choice(("idle_stretch", "idle_yawn")),
                                     once=True)
                    return

    def _start_current(self) -> None:
        """单次动作播完或需要复位时，回到常驻动作。"""
        if self._hd_clips:
            self.play_action(self._sticky_action or "idle")
        else:
            self._apply_sticker_set()

    def next_sticker(self) -> None:
        """换一张：丝滑版随机动作；表情包版随机套图。"""
        if self._resolved_skin == "fish_hd" and self._hd_clips:
            choices = [a for a in self._hd_clips if a != self._action]
            if choices:
                self.play_action(random.choice(choices), once=True)
            return
        if not self._sticker_sets:
            return
        self._sticker_set_idx = (self._sticker_set_idx + 1) % len(self._sticker_sets)
        self._apply_sticker_set()
        self.jump(0.4, 16)

    def _check_wanted(self) -> None:
        """检查图鉴选中的表情请求（assets/fish/wanted.json）。"""
        try:
            if not self._wanted_path.exists():
                return
            data = json.loads(self._wanted_path.read_text(encoding="utf-8"))
        except Exception:
            return
        try:
            self._wanted_path.unlink()
        except OSError:
            pass
        try:
            sid = int(data.get("set", 0))
        except (TypeError, ValueError):
            return
        for i, frames in enumerate(self._sticker_sets):
            if frames and frames[0].parent.name.zfill(3) == str(sid).zfill(3):
                self._sticker_set_idx = i
                self._apply_sticker_set()
                self._fixed_sticker = True
                self._fixed_number = sid
                self.jump(0.4, 16)
                if not self.panel.isVisible():
                    self.set_chat_mode(True)
                self._notify(f"已切换到 № {sid} 号表情 🐟")
                return
        self._notify(f"没找到 № {sid} 号表情（可选 1-100）")

    def _idx_by_number(self, n: int) -> Optional[int]:
        name = str(int(n)).zfill(3)
        return self._set_index_by_name.get(name)

    def set_emotion(self, emotion: str, duration: Optional[float] = None,
                    force: bool = False) -> None:
        """按情绪切换表情（happy/bye/sad/ok/angry/idle/busy）。"""
        if self._resolved_skin != "fish" or not self._sticker_sets:
            return
        now = time.time()
        if not force and now - self._last_emotion_at < 12:
            return
        idxs = [i for i in (self._idx_by_number(n) for n in self._emotion_map.get(emotion, []))
                if i is not None]
        if not idxs:
            return
        self._last_emotion_at = now
        self._sticker_set_idx = random.choice(idxs)
        self._apply_sticker_set()
        if duration:
            QTimer.singleShot(int(duration * 1000), self._revert_idle)

    def _set_skin(self, skin: str) -> None:
        if skin not in ("fish_hd", "gpt", "fish", "robot") or skin == self.prefs.skin:
            return
        self._update_feet_from_pos()
        self.prefs.skin = skin
        self.prefs.save()
        self._load_skin()
        self._sync_layout()
        self._apply_feet_pos()
        self._refresh_tooltip()
        self._notify("形象已切换：" + {
            "fish_hd": "大肥鱼 · 丝滑版 🐟（24fps 动作动画）",
            "gpt": "Codex 蓝色机器人 🤖",
            "fish": "大肥鱼 · 表情包 🐟",
            "robot": "经典机器人 🤖",
        }[skin])
        self.update()

    # ---------------- 丝滑动作引擎（fish_hd） ----------------

    def _load_action_skin(self, directory: Path) -> bool:
        """读取动作清单与透明帧序列。"""
        manifest = directory / "pet-manifest.json"
        if not manifest.exists():
            return False
        try:
            m = json.loads(manifest.read_text(encoding="utf-8-sig"))
        except Exception:
            return False
        clips = m.get("clips") or {}
        loaded = {}
        for name, c in clips.items():
            if not isinstance(c, dict):
                continue
            frames = [directory / f for f in c.get("frames", [])]
            frames = [f for f in frames if f.exists()]
            if len(frames) < 2:
                continue
            fm = c.get("frameMs", 42)
            if isinstance(fm, list):
                durs = [int(x) for x in fm]
                while len(durs) < len(frames):
                    durs.append(int(durs[-1]) if durs else 42)
            else:
                durs = [int(fm)] * len(frames)
            loaded[name] = {"frames": frames, "durs": durs,
                                    "loop": bool(c.get("loop", True))}
        if "idle" not in loaded:
            return False
        self._hd_clips = loaded
        self.play_action("idle")
        return True

    def play_action(self, action: str, once: Optional[bool] = None,
                    sticky: bool = False) -> None:
        """丝滑版：播放指定动作（循环属性取 manifest，once 可覆盖）。"""
        clip = self._hd_clips.get(action)
        if not clip:
            return
        self._action = action
        self._skin_frames = clip["frames"]
        self._skin_durs = clip["durs"]
        self._skin_frame = 0
        self._skin_accum = 0.0
        self._action_once = (clip["loop"] is False) if once is None else once
        if sticky:
            self._sticky_action = action
        self.update()

    def set_busy(self, which: Optional[str]) -> None:
        """进入/退出等待类状态（丝滑版用动作循环表达）。"""
        if which is None:
            if self._sticky_action:
                self._sticky_action = None
                self._start_current()
            return
        if self._hd_clips:
            act = {"autoclaw": "waiting", "custom": "thinking"}.get(which)
            if act:
                self.play_action(act, sticky=True)

    def show_result(self, ok: bool) -> None:
        """任务完成/失败的收尾表现。"""
        self._think = False
        self.send_btn.setEnabled(True)
        self._stop_status()
        if self._hd_clips:
            self._sticky_action = None
            self.play_action("success" if ok else "error", once=True)
        else:
            self.set_emotion("ok" if ok else "angry",
                             duration=6 if ok else 10, force=True)

    def react_event(self, kind: str) -> None:
        """监控事件 → 动作/表情（按当前皮肤分发）。"""
        if self._hd_clips:
            if self._sticky_action:
                return
            act = {"started": "tail", "crash": "error", "exited": "poke"}.get(kind)
            if self._resolved_skin == "gpt" and kind == "exited":
                act = "success"
            if act:
                self.play_action(act, once=True)
        else:
            emo = {"started": "happy", "crash": "sad", "exited": "bye"}.get(kind)
            if emo:
                self.set_emotion(emo, duration=8 if emo == "happy" else 6,
                                 force=(emo == "sad"))

    def is_disabled(self, number: int) -> bool:
        return number in self._disabled_numbers

    def set_sticker_fixed(self, number: int) -> bool:
        """固定到大肥鱼第 number 号表情；被禁用返回 False。"""
        if self.is_disabled(number):
            return False
        idx = self._idx_by_number(number)
        if idx is None:
            return False
        self._fixed_sticker = True
        self._fixed_number = number
        self._sticker_set_idx = idx
        self._apply_sticker_set()
        self.jump(0.4, 14)
        self.update()
        return True

    def unset_sticker_fixed(self) -> None:
        self._fixed_sticker = False
        self._fixed_number = None

    def _revert_idle(self) -> None:
        if self._fixed_sticker and self._fixed_number is not None:
            self.set_sticker_fixed(self._fixed_number)
            return
        self.set_emotion("idle", force=True)

    def _skin_pixmap(self) -> Optional[QPixmap]:
        if not self._skin_frames:
            return None
        p = self._skin_frames[self._skin_frame % len(self._skin_frames)]
        pm = self._skin_cache.get(p)
        if pm is None:
            pm = QPixmap(str(p))
            if pm.isNull():
                return None
            if pm.width() > 208:
                pm = pm.scaledToWidth(208, Qt.SmoothTransformation)
            self._skin_cache[p] = pm
            if len(self._skin_cache) > 420:
                for k in list(self._skin_cache.keys())[:80]:
                    self._skin_cache.pop(k, None)
        return pm

    def _paint_fish(self, p: QPainter, pm: QPixmap, bob: float, squish: float,
                    jump: float, excited: bool, now: float) -> None:
        w0, h0 = pm.width(), pm.height()
        scale = 200.0 / max(1, w0)
        w, h = w0 * scale, h0 * scale
        self._fish_w = w
        self._fish_h = h
        if excited:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 209, 102, 55))
            p.drawEllipse(QPointF(CX, GROUND - h / 2 - jump), w / 2 + 16, h / 2 + 16)
        p.save()
        p.translate(CX, GROUND - jump)
        sq = 1.0 + squish * 0.03
        p.scale(sq, 2.0 - sq)
        p.translate(0, -bob)
        p.drawPixmap(QRectF(-w / 2, -h, w, h), pm, QRectF(0, 0, w0, h0))
        p.restore()
        # 模式徽章（右上角）：Py / AI / AC
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(79, 140, 255, 225))
        c = QPointF(CX + w / 2 - 12, GROUND - jump - h + 16)
        p.drawEllipse(c, 15, 15)
        p.setPen(Qt.white)
        p.setFont(QFont("Microsoft YaHei", 8, QFont.Bold))
        p.drawText(QRectF(c.x() - 15, c.y() - 15, 30, 30), Qt.AlignCenter, self.mode_label())
        # 岛仔风格迷你额度圆环（左上角，展示 Codex / 反重力剩余百分比）
        self._paint_quota_rings(p, QPointF(CX - w / 2 + 16, GROUND - jump - h + 18))

    def _paint_quota_rings(self, p: QPainter, origin: QPointF) -> None:
        qs = getattr(self.win, "quota_store", None)
        if qs is None or not qs.show_ring_on_pet:
            return
        badges = []
        if qs.codex.available and qs.codex.primary:
            badges.append((qs.codex.primary.remaining_percent, qs.codex.accent_color))
        if qs.antigravity.available and qs.antigravity.primary:
            badges.append((qs.antigravity.primary.remaining_percent, qs.antigravity.accent_color))
        for idx, (rem, col_hex) in enumerate(badges[:2]):
            c = QPointF(origin.x(), origin.y() + idx * 36)
            r = 15.0
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 235))
            p.drawEllipse(c, r + 2, r + 2)
            ring_rect = QRectF(c.x() - r + 2, c.y() - r + 2, (r - 2) * 2, (r - 2) * 2)
            p.setPen(QPen(QColor("#E5E7EB"), 3.2, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawArc(ring_rect, 0, 360 * 16)
            fg = QColor("#EF4444") if rem <= 15 else (QColor("#F59E0B") if rem <= 30 else QColor(col_hex))
            p.setPen(QPen(fg, 3.2, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring_rect, 90 * 16, int(-round(max(0.0, min(100.0, rem)) / 100.0 * 360.0 * 16)))
            p.setPen(QColor("#111827"))
            p.setFont(QFont("Microsoft YaHei UI", 7, QFont.Bold))
            p.drawText(QRectF(c.x() - r, c.y() - r, r * 2, r * 2), Qt.AlignCenter, f"{int(round(rem))}")

    # ---------------- 绘制 ----------------

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        now = time.time()
        bob, squish, jump, excited = self._anim_state()

        # ---- 缩放：整体绘制以脚底锚定缩放，聊天面板不缩放 ----
        p.setTransform(self._paint_transform())

        # 地面阴影
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 42))
        p.drawEllipse(QRectF(CX - 54, GROUND - 6, 108, 13))

        skin_pm = self._skin_pixmap() if self._resolved_skin in ("fish", "fish_hd", "gpt") else None
        if skin_pm is not None:
            self._paint_fish(p, skin_pm, bob, squish, jump, excited, now)
            self._robot_rect = self._w_rect(
                QRectF(CX - 104, GROUND - self._fish_h - 6, 208, self._fish_h + 10))
            # 局部重绘区域跟随鱼身大小与跳跃幅度
            self._fish_rect = self._w_rect(
                QRectF(CX - self._fish_w / 2 - 30, GROUND - self._fish_h - jump - 48,
                       self._fish_w + 60, self._fish_h + jump + 70))
        else:
            self._paint_robot(p, bob, squish, jump, excited, now)
            self._robot_rect = self._w_rect(QRectF(CX - 70, GROUND - 138, 140, 140))
            self._fish_rect = self._w_rect(QRectF(CX - 110, GROUND - 190, 220, 215))

    def _paint_robot(self, p: QPainter, bob: float, squish: float,
                     jump: float, excited: bool, now: float) -> None:
        # ---- 机器人本体 ----
        p.save()
        p.translate(CX, GROUND - jump)
        sq = 1.0 + squish * 0.035
        p.scale(sq, 2.0 - sq)
        p.translate(0, -bob)

        # 脚
        p.setBrush(QColor("#3D6FC0"))
        p.drawRoundedRect(QRectF(-40, -9, 30, 11), 5, 5)
        p.drawRoundedRect(QRectF(10, -9, 30, 11), 5, 5)

        # 手臂（兴奋时举起来）
        if excited:
            p.drawEllipse(QRectF(-66, -92, 15, 15))
            p.drawEllipse(QRectF(51, -92, 15, 15))
        else:
            p.drawRoundedRect(QRectF(-60, -68, 13, 26), 6, 6)
            p.drawRoundedRect(QRectF(47, -68, 13, 26), 6, 6)

        # 身体（渐变）
        grad = QLinearGradient(0, -118, 0, -12)
        grad.setColorAt(0.0, QColor("#6FB1FF"))
        grad.setColorAt(1.0, QColor("#4F8CFF"))
        p.setBrush(QBrush(grad))
        p.drawRoundedRect(QRectF(-52, -118, 104, 100), 30, 30)

        # 肚皮小屏幕
        p.setBrush(QColor("#EAF3FF"))
        p.setPen(QPen(QColor("#B9CFF0"), 1))
        p.drawRoundedRect(QRectF(-33, -56, 66, 42), 12, 12)
        p.setPen(QColor("#4F8CFF"))
        p.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        label = "…" if self._think else ("!" if excited else self.mode_label())
        p.drawText(QRectF(-33, -56, 66, 42), Qt.AlignCenter, label)

        # 眼睛（白眼球 + 瞳孔跟随鼠标；眨眼时画成线）
        gp = QCursor.pos()
        xf_eye = p.combinedTransform()
        for side in (-1, 1):
            eye_c = QPointF(side * 20, -88)
            if now < self._blink_until:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#222222"))
                p.drawRoundedRect(QRectF(side * 20 - 8, -90, 16, 3.4), 1.7, 1.7)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(Qt.white)
                p.drawEllipse(eye_c, 13, 14)
                gpt = self.mapToGlobal(xf_eye.map(eye_c).toPoint())
                dx, dy = gp.x() - gpt.x(), gp.y() - gpt.y()
                d = math.hypot(dx, dy) or 1.0
                reach = min(4.5, d / 10.0)
                ox, oy = dx / d * reach, dy / d * reach
                p.setBrush(QColor("#222222"))
                p.drawEllipse(QPointF(eye_c.x() + ox, eye_c.y() + oy), 6, 6.5)
                p.setBrush(Qt.white)
                p.drawEllipse(QPointF(eye_c.x() - 3 + ox * 0.5, eye_c.y() - 4 + oy * 0.5), 2.4, 2.4)

        # 嘴
        p.setPen(QPen(QColor("#1F3B66"), 2))
        if excited:
            p.setBrush(QColor("#1F3B66"))
            p.drawEllipse(QRectF(-4, -74, 8, 8))
            p.setBrush(Qt.NoBrush)
        else:
            p.drawArc(QRectF(-9, -76, 18, 11), 30 * 16, 120 * 16)

        # 腮红
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 120, 120, 70))
        p.drawEllipse(QRectF(-40, -76, 11, 6))
        p.drawEllipse(QRectF(29, -76, 11, 6))

        # 天线 + 状态灯
        p.setPen(QPen(QColor("#4F8CFF"), 3))
        p.drawLine(QPointF(0, -118), QPointF(0, -134))
        p.setPen(Qt.NoPen)
        bulb = QColor("#FF6B6B") if excited else (QColor("#3BD1E0") if self._think else QColor("#FFD166"))
        glow = QColor(bulb)
        glow.setAlpha(50 + int(30 * abs(math.sin(now * 4))))
        p.setBrush(glow)
        p.drawEllipse(QPointF(0, -140), 12, 12)
        p.setBrush(bulb)
        p.drawEllipse(QPointF(0, -140), 6, 6)
        p.restore()
        self._paint_quota_rings(p, QPointF(CX - 54, GROUND - jump - 118))

    def closeEvent(self, event) -> None:  # noqa: N802
        self._anim.stop()
        self._wanted_timer.stop()
        self._claw_timer.stop()
        self._status_timer.stop()
        self._zoom_timer.stop()
        if self._worker is not None and self._worker.isRunning():
            self._worker.quit()
            self._worker.wait(1200)
        self.remember_position()
        super().closeEvent(event)
