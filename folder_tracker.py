"""文件夹快速访问：统计（今日/本周/本月/总计）+ 顺序/置顶 + 资源管理器访问追踪。

数据存 desktop-robot/folders.json；资源管理器访问通过轮询
%APPDATA%\\Microsoft\\Windows\\Recent\\*.lnk 解析目标文件夹获得。
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from config import app_dir

STORE_PATH = app_dir() / "folders.json"


def _dkey(ts: Optional[float] = None) -> str:
    return "d:" + datetime.fromtimestamp(ts if ts is not None else time.time()).strftime("%Y-%m-%d")


def _wkey(ts: Optional[float] = None) -> str:
    iso = datetime.fromtimestamp(ts if ts is not None else time.time()).isocalendar()
    return f"w:{iso[0]}-W{iso[1]:02d}"


def _mkey(ts: Optional[float] = None) -> str:
    return "m:" + datetime.fromtimestamp(ts if ts is not None else time.time()).strftime("%Y-%m")


def _norm(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


class FolderStore(QObject):
    """文件夹条目与访问计数。changed 信号在数据变化后发出。"""

    changed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.path = STORE_PATH
        self.items: list[dict] = []
        self.order_mode = "smart"      # smart/today/week/month/total/recent/manual
        self.auto_track = True
        self._tool_open_ts: dict[str, float] = {}
        self._load()

    # ---- 持久化 ----

    def _load(self) -> None:
        try:
            if self.path.exists():
                data = json.loads(self.path.read_text(encoding="utf-8-sig"))
                self.items = data.get("items", [])
                self.order_mode = data.get("order_mode", "smart")
                self.auto_track = bool(data.get("auto_track", True))
        except Exception:
            self.items = []

    def save(self) -> None:
        try:
            self.path.write_text(
                json.dumps({"items": self.items, "order_mode": self.order_mode,
                            "auto_track": self.auto_track},
                           ensure_ascii=False, indent=1),
                encoding="utf-8")
        except Exception:
            pass
        self.changed.emit()

    # ---- 条目操作 ----

    @staticmethod
    def _norm(path: str) -> str:
        return _norm(path)

    def _find(self, path: str) -> Optional[dict]:
        n = _norm(path)
        for it in self.items:
            if _norm(it["path"]) == n:
                return it
        return None

    def add(self, path: str, source: str = "manual") -> dict:
        path = os.path.normpath(path)
        it = self._find(path)
        if it:
            return it
        it = {"path": path, "name": os.path.basename(path) or path,
              "pinned": False, "order": len(self.items),
              "counts": {"total": 0}, "last_open": 0.0, "source": source}
        self.items.append(it)
        self.save()
        return it

    def remove(self, path: str) -> None:
        n = _norm(path)
        self.items = [it for it in self.items if _norm(it["path"]) != n]
        self.save()

    def set_pinned(self, path: str, pinned: bool) -> None:
        it = self._find(path)
        if it:
            it["pinned"] = bool(pinned)
            self.save()

    def set_order(self, ordered_paths: list[str]) -> None:
        """手动模式：按界面上的当前顺序保存。"""
        for i, pth in enumerate(ordered_paths):
            it = self._find(pth)
            if it:
                it["order"] = i
        self.save()

    def set_order_mode(self, mode: str) -> None:
        self.order_mode = mode
        self.save()

    def items_sorted(self) -> list[dict]:
        """按当前排序模式返回条目；置顶的永远在最前。"""
        mode = self.order_mode

        def metric(it: dict):
            c = it.get("counts", {})
            return (c.get(_dkey(), 0), c.get(_wkey(), 0), c.get(_mkey(), 0),
                    c.get("total", 0), it.get("last_open", 0.0))

        def sort_key(it: dict):
            if mode == "today":
                return (metric(it)[0], metric(it)[3])
            if mode == "week":
                return (metric(it)[1], metric(it)[3])
            if mode == "month":
                return (metric(it)[2], metric(it)[3])
            if mode == "total":
                return (metric(it)[3],)
            if mode == "recent":
                return (it.get("last_open", 0.0),)
            if mode == "manual":
                return (it.get("order", 0),)
            # smart：今日 > 本周 > 本月 > 总计 > 最近
            return metric(it)

        is_manual = (mode == "manual")
        pinned = sorted((it for it in self.items if it.get("pinned")), key=sort_key, reverse=not is_manual)
        rest = sorted((it for it in self.items if not it.get("pinned")), key=sort_key, reverse=not is_manual)
        return pinned + rest

    # ---- 计数 ----

    def bump(self, path: str, opened: bool) -> None:
        """访问计数 +1；opened=True 表示由本工具打开（更新最近打开时间）。"""
        now = time.time()
        it = self._find(path) or self.add(path, "auto")
        c = it.setdefault("counts", {})
        c["total"] = c.get("total", 0) + 1
        for k in (_dkey(now), _wkey(now), _mkey(now)):
            c[k] = c.get(k, 0) + 1
        if opened:
            it["last_open"] = now
            self._tool_open_ts[_norm(path)] = now
        self.save()

    def bump_recent(self, path: str) -> None:
        """资源管理器访问计数；工具刚打开过的 90 秒内不重复计数。"""
        norm = _norm(path)
        if time.time() - self._tool_open_ts.get(norm, 0) < 90:
            return
        self.bump(path, opened=False)

    # ---- 打开 ----

    def open(self, path: str) -> bool:
        try:
            os.startfile(path)  # noqa: S606 本地受信任路径
        except Exception:
            return False
        self.bump(path, opened=True)
        return True


class RecentWatcher(QObject):
    """轮询 Windows「最近使用」目录，解析出新访问的文件夹。"""

    folders_seen = Signal(list)   # list[str]：文件夹路径（含重复 = 访问次数）
    poll_finished = Signal(list)  # 异步扫描完成通知（含本次列表）

    POLL_MS = 90000

    def __init__(self, store: FolderStore, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.store = store
        self._recent_dir: Optional[Path] = None
        self._recent_resolved = False
        self._last_poll = time.time()
        self._polling = False
        self._lock = threading.Lock()
        self._timer = QTimer(self)
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self.poll_async)
        self.poll_finished.connect(self._on_async_done)

    def _resolve_recent_dir(self) -> Optional[Path]:
        """多级解析「最近使用」目录（环境变量可能为空，不能只信 APPDATA）。"""
        if self._recent_resolved:
            return self._recent_dir or None
        self._recent_resolved = True
        candidates: list[Path] = []
        appdata = os.environ.get("APPDATA") or ""
        if appdata:
            candidates.append(Path(appdata) / "Microsoft" / "Windows" / "Recent")
        profile = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        if profile and Path(profile).exists():
            candidates.append(Path(profile) / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Recent")
        for p in candidates:
            if p.is_dir():
                self._recent_dir = p
                return p
        # 最后兜底：问 Windows 要真实路径
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                 "[Environment]::GetFolderPath('Recent')"],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=30)
            p = (r.stdout or "").strip()
            if p and Path(p).is_dir():
                self._recent_dir = Path(p)
                return self._recent_dir
        except Exception:
            pass
        return None

    def start(self) -> None:
        self.poll_async()
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def _on_async_done(self, dirs: list) -> None:
        if dirs:
            self.folders_seen.emit(dirs)

    def poll_async(self, force: bool = False) -> None:
        """在后台线程扫描 Recent，避免 PowerShell COM 调用卡顿主界面。"""
        with self._lock:
            if self._polling:
                return
            self._polling = True

        def _worker() -> None:
            try:
                dirs = self._scan_recent(force=force)
                self.poll_finished.emit(dirs)
            finally:
                with self._lock:
                    self._polling = False

        threading.Thread(target=_worker, daemon=True).start()

    def _scan_recent(self, force: bool = False) -> list[str]:
        rd = self._resolve_recent_dir()
        if rd is None or not rd.exists():
            return []
        now = time.time()
        cutoff = 0 if force else self._last_poll
        self._last_poll = now
        lnks: list[str] = []
        for p in rd.glob("*.lnk"):
            try:
                if p.stat().st_mtime >= cutoff - 2:
                    lnks.append(str(p))
            except OSError:
                continue
        if not lnks:
            return []
        listfile = app_dir() / f".recent_list_{os.getpid()}_{threading.get_ident()}.txt"
        try:
            listfile.write_text("\n".join(lnks), encoding="utf-8")
        except OSError:
            return []
        dirs: list[str] = []
        try:
            env = os.environ.copy()
            env["PYDESKROBOT_RECENT_LIST"] = str(listfile)
            ps = (
                "$sh = New-Object -ComObject WScript.Shell;"
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                "Get-Content -LiteralPath $env:PYDESKROBOT_RECENT_LIST -Encoding UTF8 | ForEach-Object { "
                "try { $t = $sh.CreateShortcut($_).TargetPath } catch { $t = '' }; "
                "if ($t -and (Test-Path -LiteralPath $t -PathType Container)) { Write-Output $t } }"
            )
            r = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=120, env=env,
                creationflags=0x08000000)  # CREATE_NO_WINDOW：纯输出，不闪窗
            dirs = [l.strip() for l in (r.stdout or "").splitlines() if l.strip()]
        except Exception:
            dirs = []
        finally:
            try:
                listfile.unlink(missing_ok=True)
            except OSError:
                pass
        return dirs

    def poll(self, force: bool = False) -> list[str]:
        """同步扫描 Recent 新增 .lnk，解析出文件夹目标。返回本次发现的路径列表。"""
        dirs = self._scan_recent(force=force)
        if dirs:
            self.folders_seen.emit(dirs)
        return dirs
