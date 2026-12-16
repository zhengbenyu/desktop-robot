"""AI 额度监控模块：本地只读读取 Codex 会话额度，并支持 Antigravity（反重力）手动校准与倒计时。

数据与偏好存放在同目录 quota.json。
- Codex：纯本地只读扫描 ~/.codex/sessions/**/*.jsonl 最新一条 rate_limits 事件
  （不读取 auth.json 密钥、不发起外部请求）。
- Antigravity（反重力）：官方未对外提供第三方可直接读取的配额 API，
  支持查看官方说明（Settings > Models & Usage 或 agy /usage）并手动记录已用百分比与重置时间，
  倒计时到期后自动提醒刷新。
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from config import app_dir

QUOTA_PREFS_PATH = app_dir() / "quota.json"


@dataclass
class QuotaWindow:
    """单个额度周期（例如 5 小时窗口或 7 天窗口）。"""
    label: str
    used_percent: float          # 0.0 ~ 100.0
    window_minutes: int = 0
    resets_at: float = 0.0       # unix timestamp，0 表示未知

    @property
    def remaining_percent(self) -> float:
        return max(0.0, min(100.0, 100.0 - float(self.used_percent)))

    @property
    def reset_text(self) -> str:
        if not self.resets_at:
            return "重置时间未知"
        diff = int(self.resets_at - time.time())
        if diff <= 0:
            return "已到重置时间"
        days, rem = divmod(diff, 86400)
        hours, rem = divmod(rem, 3600)
        mins = rem // 60
        ts = datetime.fromtimestamp(self.resets_at).strftime("%m-%d %H:%M")
        if days > 0:
            return f"{days}天{hours}小时后重置 ({ts})"
        if hours > 0:
            return f"{hours}小时{mins}分后重置 ({ts})"
        return f"{max(1, mins)}分钟后重置 ({ts})"


@dataclass
class ProviderQuota:
    """单个 AI 服务的额度快照。"""
    provider: str                # "codex" / "antigravity"
    name: str
    available: bool = False
    plan_type: str = ""
    source_path: str = ""
    updated_at: float = 0.0
    status_text: str = ""
    accent_color: str = "#16A34A"
    windows: List[QuotaWindow] = field(default_factory=list)

    @property
    def primary(self) -> Optional[QuotaWindow]:
        return self.windows[0] if self.windows else None

    @property
    def updated_text(self) -> str:
        if not self.updated_at:
            return "尚未更新"
        return datetime.fromtimestamp(self.updated_at).strftime("%m-%d %H:%M:%S")


def _window_label(minutes: int, default: str) -> str:
    if not minutes:
        return default
    if minutes >= 1440 and minutes % 1440 == 0:
        days = minutes // 1440
        return f"{days} 天周期" if days != 7 else "每周额度"
    if minutes >= 60 and minutes % 60 == 0:
        return f"{minutes // 60} 小时周期"
    return f"{minutes} 分钟周期"


def read_codex_quota(codex_dir: Optional[Path] = None) -> ProviderQuota:
    """只读扫描 ~/.codex/sessions 最新 rate_limits 事件。"""
    base = codex_dir or (Path.home() / ".codex")
    sess_dir = base / "sessions"
    auth_file = base / "auth.json"
    q = ProviderQuota(
        provider="codex",
        name="Codex · 本机",
        source_path=str(auth_file if auth_file.exists() else sess_dir),
        accent_color="#2563EB",
    )
    if not sess_dir.is_dir():
        q.status_text = "未检测到本机 ~/.codex/sessions 目录"
        return q

    files = sorted(sess_dir.rglob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        q.status_text = "尚无 Codex 本地会话记录"
        return q

    latest_rl = None
    latest_ts = 0.0
    latest_file = None

    for f in files[:15]:
        try:
            raw = f.read_bytes()
            tail = raw[-240000:].decode("utf-8", errors="replace").splitlines()
            for line in reversed(tail):
                if "rate_limits" not in line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                payload = obj.get("payload") or {}
                rl = payload.get("rate_limits") or (payload.get("info") or {}).get("rate_limits")
                if isinstance(rl, dict) and (rl.get("primary") or rl.get("secondary")):
                    latest_rl = rl
                    latest_file = f
                    ts_str = obj.get("timestamp")
                    if isinstance(ts_str, str):
                        try:
                            latest_ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).timestamp()
                        except ValueError:
                            latest_ts = f.stat().st_mtime
                    else:
                        latest_ts = f.stat().st_mtime
                    break
        except OSError:
            continue
        if latest_rl is not None:
            break

    if latest_rl is None:
        q.status_text = "最近会话中未找到 rate_limits 额度字段"
        return q

    windows: List[QuotaWindow] = []
    for key, fallback in (("primary", "主周期"), ("secondary", "次周期")):
        wobj = latest_rl.get(key)
        if not isinstance(wobj, dict):
            continue
        used = wobj.get("used_percent")
        if not isinstance(used, (int, float)):
            continue
        win_min = int(wobj.get("window_minutes") or 0)
        resets_at = float(wobj.get("resets_at") or 0.0)
        windows.append(QuotaWindow(
            label=_window_label(win_min, fallback),
            used_percent=max(0.0, min(100.0, float(used))),
            window_minutes=win_min,
            resets_at=resets_at,
        ))

    q.available = bool(windows)
    q.windows = windows
    q.plan_type = str(latest_rl.get("plan_type") or "")
    q.updated_at = latest_ts or time.time()
    q.source_path = str(auth_file if auth_file.exists() else latest_file)
    q.status_text = f"已更新 · {len(windows)} 个额度周期" + (f" · {q.plan_type}" if q.plan_type else "")
    return q


class QuotaStore(QObject):
    """AI 额度监控与偏好持久化（quota.json）。"""

    updated = Signal()

    def __init__(self, parent: Optional[QObject] = None, path: Optional[Path] = None,
                 codex_dir: Optional[Path] = None) -> None:
        super().__init__(parent)
        self.path = path or QUOTA_PREFS_PATH
        self.codex_dir = codex_dir
        self.auto_refresh: bool = True
        self.show_ring_on_pet: bool = True
        self.codex_enabled: bool = True
        self.codex_color: str = "#2563EB"
        self.agy_enabled: bool = True
        self.agy_color: str = "#16A34A"
        self.agy_used_percent: Optional[float] = None
        self.agy_window_label: str = "当前周期"
        self.agy_resets_at: float = 0.0
        self.agy_updated_at: float = 0.0
        self.agy_plan: str = "Antigravity"

        self.codex: ProviderQuota = ProviderQuota(provider="codex", name="Codex · 本机")
        self.antigravity: ProviderQuota = ProviderQuota(provider="antigravity", name="反重力 · Antigravity")

        self._load()
        self._timer = QTimer(self)
        self._timer.setInterval(180_000)  # 默认每 3 分钟自动刷新（与岛仔一致）
        self._timer.timeout.connect(self.refresh)

    def _load(self) -> None:
        try:
            if self.path.exists():
                data = json.loads(self.path.read_text(encoding="utf-8-sig"))
                self.auto_refresh = bool(data.get("auto_refresh", True))
                self.show_ring_on_pet = bool(data.get("show_ring_on_pet", True))
                self.codex_enabled = bool(data.get("codex_enabled", True))
                self.codex_color = str(data.get("codex_color") or "#2563EB")
                self.agy_enabled = bool(data.get("agy_enabled", True))
                self.agy_color = str(data.get("agy_color") or "#16A34A")
                if isinstance(data.get("agy_used_percent"), (int, float)):
                    self.agy_used_percent = max(0.0, min(100.0, float(data["agy_used_percent"])))
                self.agy_window_label = str(data.get("agy_window_label") or "当前周期")
                self.agy_resets_at = float(data.get("agy_resets_at") or 0.0)
                self.agy_updated_at = float(data.get("agy_updated_at") or 0.0)
                self.agy_plan = str(data.get("agy_plan") or "Antigravity")
        except Exception:
            pass

    def save(self) -> None:
        try:
            self.path.write_text(
                json.dumps({
                    "auto_refresh": self.auto_refresh,
                    "show_ring_on_pet": self.show_ring_on_pet,
                    "codex_enabled": self.codex_enabled,
                    "codex_color": self.codex_color,
                    "agy_enabled": self.agy_enabled,
                    "agy_color": self.agy_color,
                    "agy_used_percent": self.agy_used_percent,
                    "agy_window_label": self.agy_window_label,
                    "agy_resets_at": self.agy_resets_at,
                    "agy_updated_at": self.agy_updated_at,
                    "agy_plan": self.agy_plan,
                }, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def start(self) -> None:
        self.refresh()
        if self.auto_refresh:
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def set_auto_refresh(self, on: bool) -> None:
        self.auto_refresh = bool(on)
        if self.auto_refresh:
            self._timer.start()
        else:
            self._timer.stop()
        self.save()
        self.updated.emit()

    def set_show_ring(self, on: bool) -> None:
        self.show_ring_on_pet = bool(on)
        self.save()
        self.updated.emit()

    def set_codex_color(self, color: str) -> None:
        self.codex_color = color
        self.codex.accent_color = color
        self.save()
        self.updated.emit()

    def set_agy_color(self, color: str) -> None:
        self.agy_color = color
        self.antigravity.accent_color = color
        self.save()
        self.updated.emit()

    def set_antigravity_manual(self, used_percent: float, reset_hours: float = 0.0,
                               plan: str = "Antigravity") -> None:
        """手动同步一次反重力已用百分比（从 Settings > Models & Usage 或 agy /usage 查看后录入）。"""
        self.agy_used_percent = max(0.0, min(100.0, float(used_percent)))
        self.agy_updated_at = time.time()
        self.agy_resets_at = (self.agy_updated_at + reset_hours * 3600.0) if reset_hours > 0 else 0.0
        self.agy_plan = plan.strip() or "Antigravity"
        self.save()
        self._rebuild_antigravity()
        self.updated.emit()

    def _rebuild_antigravity(self) -> None:
        agy_dir = Path.home() / ".gemini" / "antigravity"
        q = ProviderQuota(
            provider="antigravity",
            name="反重力 · Antigravity",
            plan_type=self.agy_plan,
            source_path=str(agy_dir) if agy_dir.exists() else "未检测到本机配置目录",
            accent_color=self.agy_color,
        )
        if self.agy_used_percent is not None:
            q.available = True
            q.updated_at = self.agy_updated_at
            q.windows = [QuotaWindow(
                label=self.agy_window_label,
                used_percent=self.agy_used_percent,
                resets_at=self.agy_resets_at,
            )]
            q.status_text = "手动校准记录 · 可在 Antigravity「Settings > Models & Usage」或 agy /usage 核对"
        else:
            q.available = False
            q.status_text = "官方未开放第三方配额 API，请在 Antigravity 查看后点击「录入校准」同步圆环"
        self.antigravity = q

    def refresh(self) -> None:
        self.codex = read_codex_quota(self.codex_dir)
        self.codex.accent_color = self.codex_color
        self._rebuild_antigravity()
        self.updated.emit()

    def summary_lines(self) -> List[str]:
        """供聊天口令与悬浮提示使用的紧凑摘要。"""
        lines = []
        if self.codex.available and self.codex.primary:
            w = self.codex.primary
            lines.append(
                f"Codex（{self.codex.plan_type or '本机'}）：已用 {w.used_percent:.0f}% / 剩余 {w.remaining_percent:.0f}% · {w.label} · {w.reset_text}"
            )
        else:
            lines.append(f"Codex：{self.codex.status_text}")
        if self.antigravity.available and self.antigravity.primary:
            w = self.antigravity.primary
            lines.append(
                f"反重力（{self.antigravity.plan_type}）：已用 {w.used_percent:.0f}% / 剩余 {w.remaining_percent:.0f}% · {w.reset_text}"
            )
        else:
            lines.append("反重力：暂未校准（可在「AI 额度」页录入，或在 Antigravity Settings > Models & Usage 查看）")
        return lines
