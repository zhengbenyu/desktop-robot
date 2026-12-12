"""Claude/DSH 等应用的窗口枚举、激活与启动。

- 枚举所有可见顶层窗口（ctypes EnumWindows，零第三方依赖）
- 按关键词（进程名或窗口标题）过滤出 Claude/DSH 对话窗口
- 激活/切换到指定窗口（含最小化恢复）
- apps.json 保存程序路径与关键词
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Optional

import psutil
from PySide6.QtCore import QObject, QTimer, Signal

from config import app_dir

user32 = ctypes.windll.user32
wintypes = ctypes.wintypes
EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

# 常见安装位置（按顺序探测）
LAUNCH_HINTS = (
    r"%LOCALAPPDATA%\Programs\Claude\claude.exe",
    r"%LOCALAPPDATA%\AnthropicClaude\claude.exe",
    r"%LOCALAPPDATA%\Programs\claude\claude.exe",
    r"D:\DeepSeek\DeepSeek Harness.exe",
    r"D:\DeepSeek\dsh.exe",
)


class AppsConfig:
    """Claude/DSH 集成配置：程序路径 + 窗口关键词，存 apps.json。"""

    def __init__(self) -> None:
        self.path = app_dir() / "apps.json"
        self.claude_path: str = ""
        self.codex_launch: str = "shell:AppsFolder\\OpenAI.Codex_2p2nqsd0c76g0!App"
        self.sessions_bat: str = str(
            Path.home() / ".claude" / "tools" / "打开重启前的对话窗口.bat")
        self.keywords: list[str] = ["claude", "codex", "chatgpt", "dsh", "harness"]
        self._load()

    def _load(self) -> None:
        try:
            if self.path.exists():
                data = json.loads(self.path.read_text(encoding="utf-8-sig"))
                self.claude_path = str(data.get("claude_path", "") or "")
                cl = data.get("codex_launch")
                if isinstance(cl, str) and cl.strip():
                    self.codex_launch = cl.strip()
                sb = data.get("sessions_bat")
                if isinstance(sb, str) and sb.strip():
                    self.sessions_bat = sb.strip()
                saved = data.get("keywords")
                base = ["claude", "codex", "chatgpt", "dsh", "harness"]
                if isinstance(saved, list) and saved:
                    self.keywords = [str(k).strip() for k in saved if str(k).strip()]
                    for k in base:
                        if k not in self.keywords:
                            self.keywords.append(k)
                else:
                    self.keywords = base
        except Exception:
            pass

    def save(self) -> None:
        try:
            self.path.write_text(
                json.dumps({"claude_path": self.claude_path,
                            "codex_launch": self.codex_launch,
                            "sessions_bat": self.sessions_bat,
                            "keywords": self.keywords},
                           ensure_ascii=False, indent=1),
                encoding="utf-8")
        except Exception:
            pass

    def set_keywords(self, keywords: list[str]) -> None:
        self.keywords = [k for k in keywords if k] or ["claude"]
        self.save()


def list_visible_windows() -> list[dict]:
    """枚举所有可见的顶层窗口：hwnd / title / pid / minimized。"""
    out: list[dict] = []
    pid = wintypes.DWORD()

    @EnumWindowsProc
    def cb(hwnd, _lp):  # noqa: N802
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        pid.value = 0
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        out.append({"hwnd": int(hwnd), "title": buf.value,
                    "pid": int(pid.value),
                    "minimized": bool(user32.IsIconic(hwnd))})
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return out


def match_keywords(process_name: str, title: str, keywords: list[str]) -> bool:
    hay = (process_name + " " + title).lower()
    return any(k.lower() in hay for k in keywords if k)


def filter_app_windows(windows: list[dict], keywords: list[str],
                       exclude_pids: set = frozenset()) -> list[dict]:
    """筛出应用窗口：关键词命中，或标题带 ✳（Claude Code 会话窗口）。"""
    results: list[dict] = []
    for w in windows:
        if w["pid"] in exclude_pids:
            continue
        if "pydeskrobot" in w["title"].lower():
            continue
        try:
            pname = psutil.Process(w["pid"]).name()
        except Exception:
            continue
        if match_keywords(pname, w["title"], keywords) or "✳" in w["title"]:
            results.append({**w, "process": pname, "is_session": "✳" in w["title"]})
    return results


def activate_window(hwnd: int) -> None:
    """恢复并切换到指定窗口（处理最小化与前台锁定）。"""
    SW_RESTORE = 9
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    user32.ShowWindow(hwnd, 5)  # SW_SHOW
    user32.SetForegroundWindow(hwnd)
    if user32.GetForegroundWindow() != hwnd:
        user32.SwitchToThisWindow(hwnd, True)


def launch_program(exe_path: str) -> bool:
    """exe 路径直接启动；shell: URI（如 MSIX 商店应用 Codex/ChatGPT）经 os.startfile 启动。"""
    if exe_path and str(exe_path).lower().startswith("shell:"):
        try:
            os.startfile(str(exe_path))  # noqa: S606 商店应用
            return True
        except OSError:
            return False
    if exe_path and os.path.isfile(exe_path):
        subprocess.Popen([exe_path], cwd=str(Path(exe_path).parent))
        return True
    return False


CLAUDE_PROJECTS = Path.home() / ".claude" / "projects"


def _session_title(jsonl: Path) -> str:
    """从会话 jsonl 的前 200 行里提取首条用户消息作为标题。"""
    try:
        with open(jsonl, encoding="utf-8", errors="replace") as f:
            for _ in range(200):
                line = f.readline()
                if not line:
                    break
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if obj.get("type") != "user":
                    continue
                msg = obj.get("message") or {}
                content = msg.get("content")
                text = ""
                if isinstance(content, str):
                    text = content
                elif isinstance(content, list):
                    for part in content:
                        if isinstance(part, dict) and part.get("type") == "text":
                            text = str(part.get("text", ""))
                            break
                text = " ".join(text.split())
                if text:
                    return text[:60]
    except Exception:
        pass
    return ""


def list_claude_sessions(limit: int = 200) -> list[dict]:
    """列出 .claude/projects 下的全部会话（含已关闭），按最后活跃排序。"""
    out: list[dict] = []
    if not CLAUDE_PROJECTS.exists():
        return out
    for f in CLAUDE_PROJECTS.glob("*/*.jsonl"):
        try:
            st = f.stat()
        except OSError:
            continue
        out.append({"sid": f.stem, "project": f.parent.name,
                    "mtime": st.st_mtime, "size": st.st_size,
                    "file": str(f)})
    out.sort(key=lambda x: -x["mtime"])
    out = out[:int(limit)]
    for s in out:
        s["title"] = _session_title(Path(s["file"])) or s["sid"][:8]
        s["mtime_text"] = time.strftime("%m-%d %H:%M", time.localtime(s["mtime"]))
    return out


def resume_claude_session(sid: str, title: str) -> bool:
    """用 resume_session.ps1 恢复打开一个 Claude Code 会话窗口（可见）。"""
    ps1 = Path.home() / ".claude" / "tools" / "resume_session.ps1"
    if not ps1.exists():
        return False
    subprocess.Popen(
        ["powershell", "-NoExit", "-ExecutionPolicy", "Bypass",
         "-File", str(ps1), "-SessionId", sid, "-Title", title,
         "-Prompt", "继续之前的话题，简要回顾当前进展"],
        cwd=str(Path.home()))
    return True


def find_installed_program(extra: str = "") -> str:
    """按常见安装位置探测 Claude/DSH 主程序。"""
    for raw in LAUNCH_HINTS + ((extra,) if extra else ()):
        p = Path(os.path.expandvars(raw))
        if p.is_file():
            return str(p)
    return ""


class AppWindowWatcher(QObject):
    """定时枚举并广播命中关键词的应用窗口。"""

    windows_updated = Signal(list)

    def __init__(self, keywords: list[str], parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.keywords = list(keywords) or ["claude"]
        self._timer = QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self.refresh)

    def start(self) -> None:
        self.refresh()
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def refresh(self) -> list[dict]:
        wins = filter_app_windows(list_visible_windows(), self.keywords,
                                  exclude_pids={os.getpid()})
        self.windows_updated.emit(wins)
        return wins
