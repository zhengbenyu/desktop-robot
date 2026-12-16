"""岛仔风格 UI 组件与 AI 额度监控面板。

包含：
- ToggleSwitch：iOS / 岛仔风格绿色拨动开关
- QuotaRingWidget：抗锯齿环形额度进度条（剩余百分比 + 主题色）
- make_sidebar_icon：岛仔风格彩色圆角图标
- QuotaPage：复刻岛仔「AI 额度」卡片式界面（Codex 实时监测 + 反重力校准同步）
- ISLAND_QSS：岛仔浅色高级感全局样式表
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from quota_monitor import ProviderQuota, QuotaStore

PALETTE_COLORS = (
    ("#7C3AED", "紫色"),
    ("#EA580C", "橙色"),
    ("#2563EB", "蓝色"),
    ("#06B6D4", "青色"),
    ("#EC4899", "粉色"),
    ("#EAB308", "琥珀"),
    ("#16A34A", "翠绿"),
)

ISLAND_QSS = """
QMainWindow, QDialog {
    background: #F4F6F9;
    color: #1D2129;
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif;
}
QMenuBar {
    background: #FFFFFF;
    border-bottom: 1px solid #EAECEF;
    padding: 3px 8px;
    color: #333A45;
}
QMenuBar::item {
    padding: 4px 10px;
    border-radius: 7px;
}
QMenuBar::item:selected {
    background: #E8F0FE;
    color: #2563EB;
}
#islandSidebar {
    background: #F0F3F7;
    border-right: 1px solid #E3E7EE;
}
#islandSidebarTitle {
    color: #6B7280;
    font-size: 12px;
    font-weight: 600;
    padding-left: 4px;
}
#islandSearch {
    background: #FFFFFF;
    border: 1px solid #DDE3EC;
    border-radius: 10px;
    padding: 6px 10px;
    font-size: 13px;
}
#islandSearch:focus {
    border: 1.5px solid #2563EB;
}
#islandNavList {
    background: transparent;
    border: none;
    outline: none;
    padding: 2px 0;
}
#islandNavList::item {
    border-radius: 10px;
    padding: 7px 10px;
    margin: 2px 0;
    color: #272E3B;
    font-size: 13px;
    font-weight: 500;
}
#islandNavList::item:hover:!selected {
    background: #E6ECF4;
}
#islandNavList::item:selected {
    background: #DCE6F3;
    color: #111827;
    font-weight: 600;
}
#islandContentWrap {
    background: #F7F8FA;
}
QFrame#islandCard {
    background: #FFFFFF;
    border: 1px solid #EAEEF4;
    border-radius: 14px;
}
QLabel#islandPageTitle {
    font-size: 18px;
    font-weight: 700;
    color: #111827;
}
QLabel#islandSectionLabel {
    font-size: 12px;
    font-weight: 600;
    color: #6B7280;
    margin-top: 6px;
}
QLabel#islandRowTitle {
    font-size: 14px;
    font-weight: 600;
    color: #1F2937;
}
QLabel#islandRowSub {
    font-size: 12px;
    color: #6B7280;
}
QLabel#islandBadge {
    background: #DBEAFE;
    color: #1D4ED8;
    border-radius: 8px;
    padding: 3px 9px;
    font-size: 12px;
    font-weight: 600;
}
QLabel#islandBadgeGreen {
    background: #DCFCE7;
    color: #15803D;
    border-radius: 8px;
    padding: 3px 9px;
    font-size: 12px;
    font-weight: 600;
}
QGroupBox {
    background: #FFFFFF;
    border: 1px solid #EAEEF4;
    border-radius: 14px;
    margin-top: 10px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
    color: #1F2937;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    background: #F7F8FA;
    border-radius: 4px;
}
QTabWidget::pane {
    background: #FFFFFF;
    border: 1px solid #EAEEF4;
    border-radius: 14px;
    padding: 8px;
    top: -1px;
}
QTabBar::tab {
    background: #E9EEF5;
    color: #4B5563;
    padding: 6px 14px;
    margin-right: 4px;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
    font-weight: 500;
}
QTabBar::tab:selected {
    background: #FFFFFF;
    color: #2563EB;
    border: 1px solid #EAEEF4;
    border-bottom-color: #FFFFFF;
    font-weight: 600;
}
QTabBar::tab:hover:!selected {
    background: #DFE7F3;
}
QLineEdit, QPlainTextEdit, QComboBox, QDoubleSpinBox {
    background: #F5F7FA;
    border: 1px solid #DDE3EC;
    border-radius: 9px;
    padding: 5px 10px;
    color: #1D2129;
    selection-background-color: #2563EB;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {
    background: #FFFFFF;
    border: 1.5px solid #2563EB;
}
QPushButton {
    background: #F1F4F8;
    color: #1F2937;
    border: 1px solid #E2E7EF;
    border-radius: 9px;
    padding: 6px 13px;
    font-weight: 500;
}
QPushButton:hover {
    background: #E5ECF6;
    border-color: #C7D6EE;
    color: #1D4ED8;
}
QPushButton:pressed {
    background: #D8E4F7;
}
QPushButton:disabled {
    background: #F3F4F6;
    color: #9CA3AF;
    border-color: #E5E7EB;
}
QPushButton#primaryBtn {
    background: #2563EB;
    color: #FFFFFF;
    border: none;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background: #1D4ED8;
    color: #FFFFFF;
}
QPushButton#chipBtn {
    background: #EEF4FF;
    color: #2563EB;
    border: 1px solid #D6E4FF;
    border-radius: 12px;
    padding: 3px 10px;
    font-size: 12px;
}
QPushButton#chipBtn:hover {
    background: #DBE8FF;
}
QTreeWidget, QListWidget {
    background: #FFFFFF;
    alternate-background-color: #F9FAFB;
    border: 1px solid #EAEEF4;
    border-radius: 10px;
    outline: none;
}
QTreeWidget::item, QListWidget::item {
    padding: 4px 3px;
    border-radius: 5px;
}
QTreeWidget::item:selected, QListWidget::item:selected {
    background: #E6F0FF;
    color: #1E3A8A;
}
QHeaderView::section {
    background: #F5F7FA;
    color: #4B5563;
    border: none;
    border-right: 1px solid #EAEEF4;
    border-bottom: 1px solid #EAEEF4;
    padding: 6px 6px;
    font-weight: 600;
}
QStatusBar {
    background: #FFFFFF;
    border-top: 1px solid #EAECEF;
    color: #4B5563;
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #CBD5E1;
    min-height: 24px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #94A3B8;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""


def make_sidebar_icon(bg_hex: str, glyph: str, size: int = 24) -> QIcon:
    """生成岛仔侧边栏风格的彩色圆角方块图标。"""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(bg_hex))
    p.drawRoundedRect(QRectF(1, 1, size - 2, size - 2), 6, 6)
    p.setPen(Qt.white)
    p.setFont(QFont("Microsoft YaHei UI", max(8, int(size * 0.48)), QFont.Bold))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, glyph)
    p.end()
    return QIcon(pm)


class ToggleSwitch(QWidget):
    """岛仔 / iOS 风格绿色拨动开关。"""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._checked = bool(checked)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.PointingHandCursor)

    def isChecked(self) -> bool:  # noqa: N802
        return self._checked

    def setChecked(self, val: bool) -> None:  # noqa: N802
        val = bool(val)
        if self._checked != val:
            self._checked = val
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self._checked = not self._checked
            self.update()
            self.toggled.emit(self._checked)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        track = QColor("#22C55E") if self._checked else QColor("#D1D5DB")
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 12, 12)
        knob_x = self.width() - 21 if self._checked else 3
        p.setBrush(Qt.white)
        p.drawEllipse(QRectF(knob_x, 3, 18, 18))
        p.end()


class QuotaRingWidget(QWidget):
    """岛仔风格圆环额度进度条（显示剩余百分比）。"""

    def __init__(self, size: int = 66, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._remaining: Optional[float] = None
        self._color = QColor("#16A34A")
        self._label = "—"
        self.setFixedSize(size, size)

    def set_quota(self, remaining_percent: Optional[float], color_hex: str) -> None:
        self._remaining = remaining_percent
        self._color = QColor(color_hex or "#16A34A")
        self._label = f"{int(round(remaining_percent))}%" if remaining_percent is not None else "—"
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        pad = 6
        rect = QRectF(pad, pad, w - pad * 2, h - pad * 2)
        pen_bg = QPen(QColor("#E5E7EB"), 6, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen_bg)
        p.drawArc(rect, 0, 360 * 16)
        if self._remaining is not None:
            rem = max(0.0, min(100.0, self._remaining))
            ring_color = self._color
            if rem <= 15:
                ring_color = QColor("#EF4444")
            elif rem <= 30:
                ring_color = QColor("#F59E0B")
            pen_fg = QPen(ring_color, 6, Qt.SolidLine, Qt.RoundCap)
            p.setPen(pen_fg)
            span = int(-round(rem / 100.0 * 360.0 * 16))
            p.drawArc(rect, 90 * 16, span)
        p.setPen(QColor("#111827"))
        p.setFont(QFont("Microsoft YaHei UI", max(9, int(w * 0.2)), QFont.Bold))
        p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, self._label)
        p.end()


def _make_card() -> QFrame:
    card = QFrame()
    card.setObjectName("islandCard")
    return card


def _color_dot_row(current: str, on_pick) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(8)
    lbl = QLabel("颜色")
    lbl.setObjectName("islandRowSub")
    row.addWidget(lbl)
    for hex_code, tip in PALETTE_COLORS:
        btn = QPushButton("")
        btn.setFixedSize(20, 20)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip(tip)
        border = "2px solid #111827" if hex_code.lower() == (current or "").lower() else "1px solid #E5E7EB"
        btn.setStyleSheet(
            f"QPushButton{{background:{hex_code};border:{border};border-radius:10px;padding:0;}}"
            f"QPushButton:hover{{border:2px solid #374151;}}"
        )
        btn.clicked.connect(lambda _c=False, c=hex_code: on_pick(c))
        row.addWidget(btn)
    row.addStretch(1)
    return row


class QuotaPage(QWidget):
    """岛仔风格「AI 额度」监控页面（Codex 实时 + 反重力校准）。"""

    def __init__(self, store: QuotaStore, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.store = store

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea{background:transparent;}")
        outer.addWidget(scroll)

        body = QWidget()
        body.setStyleSheet("background:transparent;")
        v = QVBoxLayout(body)
        v.setContentsMargins(16, 12, 16, 18)
        v.setSpacing(12)
        scroll.setWidget(body)

        title_row = QHBoxLayout()
        title = QLabel("AI 额度")
        title.setObjectName("islandPageTitle")
        self.refresh_btn = QPushButton("刷新额度")
        self.refresh_btn.setObjectName("primaryBtn")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.clicked.connect(self.store.refresh)
        title_row.addWidget(title)
        title_row.addStretch(1)
        title_row.addWidget(self.refresh_btn)
        v.addLayout(title_row)

        # ---- 卡片 1：监控开关 ----
        sw_card = _make_card()
        sw_lay = QVBoxLayout(sw_card)
        sw_lay.setContentsMargins(16, 14, 16, 14)
        sw_lay.setSpacing(12)

        r1 = QHBoxLayout()
        t1 = QVBoxLayout()
        t1.setSpacing(2)
        l1 = QLabel("自动定时刷新")
        l1.setObjectName("islandRowTitle")
        s1 = QLabel("每 3 分钟自动更新本地 Codex 额度，也可随时手动刷新")
        s1.setObjectName("islandRowSub")
        t1.addWidget(l1)
        t1.addWidget(s1)
        self.auto_sw = ToggleSwitch(self.store.auto_refresh)
        self.auto_sw.toggled.connect(self.store.set_auto_refresh)
        r1.addLayout(t1, 1)
        r1.addWidget(self.auto_sw)
        sw_lay.addLayout(r1)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color:#EEF1F6;")
        sw_lay.addWidget(sep)

        r2 = QHBoxLayout()
        t2 = QVBoxLayout()
        t2.setSpacing(2)
        l2 = QLabel("桌面宠物显示额度圆环")
        l2.setObjectName("islandRowTitle")
        s2 = QLabel("在桌面悬浮宠物旁显示实时剩余额度圆环，悬停查看详情")
        s2.setObjectName("islandRowSub")
        t2.addWidget(l2)
        t2.addWidget(s2)
        self.ring_sw = ToggleSwitch(self.store.show_ring_on_pet)
        self.ring_sw.toggled.connect(self.store.set_show_ring)
        r2.addLayout(t2, 1)
        r2.addWidget(self.ring_sw)
        sw_lay.addLayout(r2)
        v.addWidget(sw_card)

        # ---- 账号标题 ----
        acc_lbl = QLabel("监控账号")
        acc_lbl.setObjectName("islandSectionLabel")
        v.addWidget(acc_lbl)

        # ---- 卡片 2：Codex 实时额度 ----
        self.codex_card = _make_card()
        c_lay = QVBoxLayout(self.codex_card)
        c_lay.setContentsMargins(16, 14, 16, 14)
        c_lay.setSpacing(10)

        c_top = QHBoxLayout()
        self.codex_ring = QuotaRingWidget(66)
        c_info = QVBoxLayout()
        c_info.setSpacing(4)
        c_head = QHBoxLayout()
        c_name = QLabel("Codex · 本机 1")
        c_name.setObjectName("islandRowTitle")
        self.codex_badge = QLabel("自动识别")
        self.codex_badge.setObjectName("islandBadge")
        c_head.addWidget(c_name)
        c_head.addWidget(self.codex_badge)
        c_head.addStretch(1)
        self.codex_detail = QLabel("")
        self.codex_detail.setWordWrap(True)
        self.codex_path = QLabel("")
        self.codex_path.setObjectName("islandRowSub")
        self.codex_path.setWordWrap(True)
        c_info.addLayout(c_head)
        c_info.addWidget(self.codex_detail)
        c_info.addWidget(self.codex_path)
        c_top.addWidget(self.codex_ring)
        c_top.addSpacing(12)
        c_top.addLayout(c_info, 1)
        c_lay.addLayout(c_top)
        c_lay.addLayout(_color_dot_row(self.store.codex_color, self.store.set_codex_color))
        v.addWidget(self.codex_card)

        # ---- 卡片 3：Antigravity（反重力）额度 ----
        self.agy_card = _make_card()
        a_lay = QVBoxLayout(self.agy_card)
        a_lay.setContentsMargins(16, 14, 16, 14)
        a_lay.setSpacing(10)

        a_top = QHBoxLayout()
        self.agy_ring = QuotaRingWidget(66)
        a_info = QVBoxLayout()
        a_info.setSpacing(4)
        a_head = QHBoxLayout()
        a_name = QLabel("反重力 · Antigravity")
        a_name.setObjectName("islandRowTitle")
        self.agy_badge = QLabel("手动校准")
        self.agy_badge.setObjectName("islandBadgeGreen")
        a_head.addWidget(a_name)
        a_head.addWidget(self.agy_badge)
        a_head.addStretch(1)
        self.agy_detail = QLabel("")
        self.agy_detail.setWordWrap(True)
        self.agy_note = QLabel(
            "说明：Google Antigravity 暂未向第三方开放本地额度 API，请在 Antigravity 中查看 "
            "Settings → Models & Usage（或命令行 agy /usage）后在下方快速录入已用比例，机器人将持续展示圆环并自动倒计时。"
        )
        self.agy_note.setObjectName("islandRowSub")
        self.agy_note.setWordWrap(True)
        a_info.addLayout(a_head)
        a_info.addWidget(self.agy_detail)
        a_info.addWidget(self.agy_note)
        a_top.addWidget(self.agy_ring)
        a_top.addSpacing(12)
        a_top.addLayout(a_info, 1)
        a_lay.addLayout(a_top)

        cal_row = QHBoxLayout()
        cal_row.setSpacing(8)
        cal_row.addWidget(QLabel("已用%: "))
        self.agy_used_spin = QDoubleSpinBox()
        self.agy_used_spin.setRange(0.0, 100.0)
        self.agy_used_spin.setSingleStep(5.0)
        self.agy_used_spin.setDecimals(0)
        self.agy_used_spin.setSuffix("%")
        self.agy_used_spin.setValue(self.store.agy_used_percent or 0.0)
        cal_row.addWidget(self.agy_used_spin)

        cal_row.addWidget(QLabel("距重置(小时):"))
        self.agy_reset_spin = QDoubleSpinBox()
        self.agy_reset_spin.setRange(0.0, 168.0)
        self.agy_reset_spin.setSingleStep(1.0)
        self.agy_reset_spin.setDecimals(1)
        self.agy_reset_spin.setSuffix("h")
        self.agy_reset_spin.setValue(5.0)
        cal_row.addWidget(self.agy_reset_spin)

        self.agy_save_btn = QPushButton("同步到圆环")
        self.agy_save_btn.setObjectName("primaryBtn")
        self.agy_save_btn.setCursor(Qt.PointingHandCursor)
        self.agy_save_btn.clicked.connect(self._save_agy)
        cal_row.addWidget(self.agy_save_btn)
        cal_row.addStretch(1)
        a_lay.addLayout(cal_row)
        a_lay.addLayout(_color_dot_row(self.store.agy_color, self.store.set_agy_color))
        v.addWidget(self.agy_card)

        v.addStretch(1)
        self.store.updated.connect(self.refresh_ui)
        self.refresh_ui()

    def _save_agy(self) -> None:
        self.store.set_antigravity_manual(
            used_percent=self.agy_used_spin.value(),
            reset_hours=self.agy_reset_spin.value(),
        )

    def refresh_ui(self) -> None:
        self.auto_sw.setChecked(self.store.auto_refresh)
        self.ring_sw.setChecked(self.store.show_ring_on_pet)

        # Codex
        cq: ProviderQuota = self.store.codex
        if cq.available and cq.primary:
            w = cq.primary
            self.codex_ring.set_quota(w.remaining_percent, cq.accent_color)
            self.codex_badge.setText(cq.plan_type or "当前账号")
            lines = [
                f"<b>{win.label}</b>：已用 {win.used_percent:.0f}% · <b>剩余 {win.remaining_percent:.0f}%</b> · {win.reset_text}"
                for win in cq.windows
            ]
            self.codex_detail.setText("<br>".join(lines))
            self.codex_path.setText(f"{cq.source_path}\n{cq.status_text} · 更新于 {cq.updated_text}")
        else:
            self.codex_ring.set_quota(None, cq.accent_color)
            self.codex_badge.setText("未检测到")
            self.codex_detail.setText(cq.status_text or "暂无 Codex 额度数据")
            self.codex_path.setText(cq.source_path)

        # Antigravity
        aq: ProviderQuota = self.store.antigravity
        if aq.available and aq.primary:
            w = aq.primary
            self.agy_ring.set_quota(w.remaining_percent, aq.accent_color)
            self.agy_detail.setText(
                f"<b>{w.label}</b>：已用 {w.used_percent:.0f}% · <b>剩余 {w.remaining_percent:.0f}%</b> · {w.reset_text}"
                f"（校准于 {aq.updated_text}）"
            )
        else:
            self.agy_ring.set_quota(None, aq.accent_color)
            self.agy_detail.setText("尚未录入反重力额度（可在下方填已用%同步至圆环）")
