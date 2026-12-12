"""AutoClaw 侧回复工具：把 outbox/pending_reply.txt 的内容作为一条回复追加到
outbox/claw_to_pet.jsonl（UTF-8，带时间戳），然后删除 pending 文件。

用法（在 AutoClaw 对话中）：
  1. 用 write 工具把回复文本写入 outbox/pending_reply.txt
  2. 运行: python claw_reply.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
PENDING = BASE / "outbox" / "pending_reply.txt"
OUTBOX = BASE / "outbox" / "claw_to_pet.jsonl"


def main() -> int:
    # 优先用 --text 参数（一步完成）；否则读 pending_reply.txt（兼容旧流程）
    args = sys.argv[1:]
    text = ""
    if "--text" in args:
        i = args.index("--text")
        if i + 1 < len(args):
            text = args[i + 1].strip()
    if not text and PENDING.exists():
        text = PENDING.read_text(encoding="utf-8").strip()
    if not text:
        PENDING.unlink(missing_ok=True)
        print("EMPTY")
        return 1
    rec = {"ts": datetime.now().isoformat(timespec="seconds"), "text": text}
    OUTBOX.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTBOX, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    PENDING.unlink(missing_ok=True)
    print("REPLY_SENT", len(text), "chars")
    return 0


if __name__ == "__main__":
    sys.exit(main())
