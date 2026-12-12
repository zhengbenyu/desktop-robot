"""大模型后端适配层。

通过 llm_backend 选择：
  echo                —— 内置离线规则应答（默认，无需任何 API）
  openai_compatible   —— OpenAI 兼容 Chat Completions 接口
                         （OpenAI / DeepSeek / Moonshot / Ollama / vLLM 等均可）
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import List, Optional, Tuple

from config import AppConfig
from monitor import ProcInfo

# ---------- 上下文构建 ----------


def build_context_block(procs: Optional[List[ProcInfo]], events_text: str) -> str:
    """把进程快照 + 近期事件拼成附加到用户消息后的上下文块。"""
    lines: List[str] = []
    if procs:
        lines.append(f"当前共有 {len(procs)} 个 Python 进程：")
        for p in sorted(procs, key=lambda x: -x.cpu_percent):
            cmd = p.cmdline if len(p.cmdline) <= 90 else p.cmdline[:87] + "..."
            lines.append(
                f"- pid={p.pid} {p.name} CPU={p.cpu_percent:.0f}% "
                f"内存={p.memory_mb:.0f}MB 已运行={p.age_text} 状态={p.status}"
                + (f"\n  命令：{cmd}" if cmd else "")
            )
    else:
        lines.append("当前没有检测到任何 Python 进程在运行。")
    lines.append("近期进程事件：")
    lines.append(events_text)
    return "\n".join(lines)


def build_user_message(text: str, context_block: str) -> str:
    return f"{text}\n\n[系统实时上下文]\n{context_block}"


# ---------- 离线引擎（echo 后端） ----------

_PID_RE = re.compile(r"(?:pid\s*=?\s*)(\d+)", re.IGNORECASE)


class EchoEngine:
    """不联网的内置应答：覆盖常见问题，保证机器人开箱即用。"""

    name = "echo"

    def reply(self, text: str, procs: List[ProcInfo], events_text: str) -> str:
        t = text.lower()
        procs = sorted(procs, key=lambda x: -x.cpu_percent)

        if any(k in text for k in ("几个", "多少个", "哪些", "列表", "在跑", "运行中")) or "list" in t:
            if not procs:
                return "现在没有检测到任何 Python 进程在运行。跑一个脚本试试，我马上就能看到它！"
            rows = [
                f"{i}. pid={p.pid}  CPU {p.cpu_percent:.0f}%  内存 {p.memory_mb:.0f}MB  已运行 {p.age_text}\n"
                f"   {p.cmdline or p.exe}"
                for i, p in enumerate(procs[:8], 1)
            ]
            more = f"\n（还有 {len(procs) - 8} 个未列出）" if len(procs) > 8 else ""
            return f"当前共 {len(procs)} 个 Python 进程：\n" + "\n".join(rows) + more

        if "cpu" in t or "占用" in text:
            if not procs:
                return "当前没有 Python 进程，无从谈起 CPU 占用。"
            p = procs[0]
            total = sum(x.cpu_percent for x in procs)
            return (
                f"最忙的是 pid={p.pid}（{p.cmdline or p.exe}），CPU {p.cpu_percent:.0f}%、"
                f"内存 {p.memory_mb:.0f}MB；全部 Python 进程合计 CPU 约 {total:.0f}%。"
            )

        if "内存" in text or "memory" in t:
            if not procs:
                return "当前没有 Python 进程在运行。"
            p = max(procs, key=lambda x: x.memory_mb)
            total = sum(x.memory_mb for x in procs)
            return (
                f"吃内存最多的是 pid={p.pid}（{p.cmdline or p.exe}），"
                f"{p.memory_mb:.0f}MB；全部 Python 进程合计约 {total:.0f}MB。"
            )

        m = _PID_RE.search(text)
        if m:
            pid = int(m.group(1))
            for p in procs:
                if p.pid == pid:
                    return (
                        f"pid={p.pid}：{p.cmdline or p.exe}\n"
                        f"CPU {p.cpu_percent:.0f}%，内存 {p.memory_mb:.0f}MB，"
                        f"已运行 {p.age_text}，状态 {p.status}。"
                    )
            return f"没找到 pid={pid}，它可能已经退出了。可以问我“现在有哪些 Python 进程”。"

        if any(k in text for k in ("启动", "退出", "刚才", "事件", "历史")):
            return f"近期进程事件如下：\n{events_text}"

        if any(k in text for k in ("你好", "在吗", "hello", "hi")):
            n = len(procs)
            return (
                f"你好！我是 PyDeskRobot 🤖 我正盯着你电脑上的 Python："
                f"当前 {n} 个进程在跑。可以问我“现在有哪些进程”“谁最占 CPU”，"
                f"或者在设置里接入大模型获得更聪明的回答。"
            )

        if "谢谢" in text or "感谢" in text:
            return "不客气！我会继续盯着你的 Python 进程的 👀"

        if "你是谁" in text or "你能做什么" in text or "帮助" in text or "help" in t:
            return (
                "我是 PyDeskRobot，运行在你桌面上的小机器人：\n"
                "1. 实时监控本机所有 Python 进程（启动/退出会提醒你）\n"
                "2. 你可以直接用自然语言问我进程情况\n"
                "3. 在设置里填入 OpenAI 兼容 API 后，我就能接入大模型聊天\n"
                "试试问我：“现在有哪些进程？”"
            )

        return (
            "这个问题我（离线模式）答不好 😅 我擅长的是盯着你的 Python 进程——"
            "可以问我“现在有哪些进程”“谁最占 CPU/memory”“pid=123 是什么”。"
            "想让我真正聊天，请在设置里接入大模型 API。"
        )


# ---------- OpenAI 兼容后端 ----------


class OpenAICompatibleEngine:
    """调用 OpenAI 兼容的 /chat/completions 接口（标准库实现，无第三方依赖）。"""

    name = "openai_compatible"

    def __init__(self, cfg: AppConfig) -> None:
        self._cfg = cfg

    def _extract_error(self, raw: bytes) -> str:
        try:
            data = json.loads(raw.decode("utf-8", "replace"))
            err = data.get("error")
            if isinstance(err, dict):
                return str(err.get("message") or err)
            if err is not None:
                return str(err)
        except Exception:
            pass
        return raw.decode("utf-8", "replace")[:300]

    def chat(self, history: List[Tuple[str, str]], user_msg: str) -> str:
        base = (self._cfg.api_base or "").strip().rstrip("/")
        if not base:
            raise RuntimeError("未配置 API 地址（api_base），请在设置中填写。")
        messages = [{"role": "system", "content": self._cfg.system_prompt}]
        messages += [{"role": r, "content": c} for (r, c) in history]
        messages.append({"role": "user", "content": user_msg})
        payload = {
            "model": self._cfg.model or "gpt-4o-mini",
            "messages": messages,
            "temperature": self._cfg.temperature,
            "stream": False,
        }
        req = urllib.request.Request(
            base + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        if self._cfg.api_key:
            req.add_header("Authorization", "Bearer " + self._cfg.api_key)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"API 返回 {e.code}：{self._extract_error(e.read())}") from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"无法连接 API：{e.reason}") from e
        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError):
            raise RuntimeError("API 响应格式异常：" + json.dumps(data, ensure_ascii=False)[:300])


def make_engine(cfg: AppConfig):
    """根据配置返回对应的对话引擎。"""
    if cfg.llm_backend == "openai_compatible":
        return OpenAICompatibleEngine(cfg)
    return EchoEngine()
