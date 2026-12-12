# PyDeskRobot 桌面机器人

一个运行在 Windows 桌面上的小机器人：**实时监控本机所有 Python 进程，并且可以像聊天一样与它对话**。支持三种对话模式，随时切换：

| 模式 | 说明 |
|---|---|
| **Python 监控** | 内置离线应答（默认）：问进程、问 CPU/内存，开箱即用 |
| **自主 AI 模型** | 接你自己的 OpenAI 兼容 API（OpenAI / DeepSeek / Kimi / 本地 Ollama 等），设置里配好就能聊 |
| **AutoClaw 机器人** | 通过文件桥直连 AutoClaw 的对话：你在机器人里说的话会送进 AutoClaw 会话，回复自动回到机器人 |

切换方式：主窗口菜单「菜单 → 对话模式」，或右键点宠物 →「对话模式」。当前模式会显示在机器人肚皮小屏幕上（Py / AI / AC）。

## AutoClaw 模式说明

- 机器人把你的消息（附上当前进程快照上下文）写入 `inbox/pet_to_claw.txt`，AutoClaw 侧监听该文件；
- AutoClaw 的回复自动推送到 `outbox/claw_to_pet.jsonl`（由 AutoClaw 在对话中执行 `python claw_reply.py --text "回复"` 完成一步推送），机器人聊天面板即时显示；
- 宠物里聊过的内容会同步进主窗口的对话记录。

## 桌面宠物形态

除了主窗口，还有一只悬浮在桌面上的**小机器宠物**（默认开启）：

- **透明置顶悬浮**，不会挡住任务栏；鼠标按住可以拖到屏幕任意位置，位置会记住（存 `pet.json`）
- **有生命感的小动作**：悬浮呼吸起伏、隔一会儿原地小跳；经典机器人形象还有眨眼和眼神跟随
- **四套形象随时切**（右键宠物 →「形象」，或聊天里说“gpt形象”“大肥鱼形象”）：**GPT 机器人**（从 ChatGPT 窗口实拍提取的蓝色小机器人，`assets/gpt_bot/`，`make_gpt_skin.py` 可重新生成）、**丝滑版大肥鱼**（24fps 透明动作动画：待机/拖拽/成功/出错/等待等 16 个动作，素材 MIT，来自 dsh-dafeiyu）、**表情包版大肥鱼**（100 张大肥鱼 GIF，素材 CC BY-NC-SA，来自 diwer/ai-biaoqingbao，图鉴页 `assets/fish/表情包图鉴.html`）、**经典机器人**（程序绘制）；有底纹的 010/024/025 已禁用（`assets/fish/disabled.json` 可编辑）
- **大小手动可调**：滚轮悬停在机器人上直接滚（每格 5%），或右键 →「形象 → 大小」（30%~200% 八档），聊天里说“变大/变小/恢复大小”也行；缩放跟随脚底锚定、聊天面板不受影响，设置存 `pet.json` 的 `scale` 字段
- **表情随事件联动**：新进程启动→摇尾巴、正常退出→戳一下、崩溃循环→眩晕+警告、AutoClaw 回复→成功动画、等待回复→等待动作、拖拽→挣扎动画
- **文件夹快速访问**（右侧「文件夹」标签）：记录每个文件夹的今日/本周/本月/总计打开次数，按访问频率排序、双击秒开、支持置顶和手动拖动排序；「从最近使用导入」可一键导入资源管理器最近打开过的文件夹；聊天里说“打开 XX 文件夹”“文件夹排行”也行
- **Claude/Codex 窗口管理**（右侧「Claude 窗口」标签）：枚举所有 Claude/ChatGPT/Codex/DSH 窗口，**标题带 ✳ 的 PowerShell 窗口自动识别为 Claude Code 会话**；双击或「激活选中」直接切换（含最小化恢复）；「启动程序」可拉起 exe 或商店版应用；**「一键重开会话」**调用 `.claude/tools/打开重启前的对话窗口.bat` 恢复全部会话窗口；关键词可自定义（apps.json）；聊天里说"打开claude窗口""claude窗口列表""打开claude窗口 2"也行
- **窗口记忆**：主窗口的大小/位置/左右分栏比例/上次停留的标签页全部自动记住（`ui_state.json`），重启后原样恢复；若显示器变化导致窗口跑到屏幕外，会自动拉回可见区域
- **表情随事件联动**（映射见 `assets/fish/emotions.json`，可自定义）：新进程启动→开心、正常退出→再见告别；**同一脚本 5 分钟内反复崩溃→哭脸 + 崩溃循环警告**；AutoClaw 回复到达→「收到」；闲着时在日常池随机换表情
- **点它就能聊天**：单击机器人本体展开聊天面板（滚动历史 + 底部输入框），Esc 收起；双击打开主窗口；右键菜单：对话模式 / 打开主窗口 / 隐藏宠物 / 退出
- 主窗口菜单「菜单 → 桌面宠物」可随时显示/隐藏；宠物里聊过的内容会同步进主窗口的对话记录，接入大模型后两处共享同一段上下文

## 功能

- **进程监控**：按设定间隔（默认 2 秒）扫描本机所有 `python*` / `py.*` 进程，展示 PID、CPU、内存、运行时长、状态、完整命令行；点击表头可排序。
- **启动/退出提醒**：有 Python 进程启动或退出时，聊天区与系统托盘都会提示。
- **对话**：左侧聊天窗口直接用自然语言提问，例如：
  - “现在有哪些 Python 进程？”
  - “谁最占 CPU？” / “谁吃内存最多？”
  - “pid=123 是什么？”
  - “刚才有什么进程启动/退出了？”
- **进程管理**：右键进程行可结束进程（带确认）、复制命令行或 PID。
- **大模型接入（预留）**：设置里切换到 “OpenAI 兼容大模型 API”，填入 API 地址 / Key / 模型名即可。发送消息时会自动把**当前进程快照 + 近期事件**作为上下文附给模型，模型能“看见”你机器的实时状态。
- **托盘常驻**：关闭窗口只是最小化到托盘，监控不中断；托盘右键可真正退出。

## 运行

```powershell
cd desktop-robot
pip install -r requirements.txt
python main.py          # 或直接双击 start_robot.bat
```

## 接入大模型（后续）

打开 菜单 → 设置 → 对话引擎 选 “OpenAI 兼容大模型 API”：

| 服务商 | API 地址 | 模型示例 |
|---|---|---|
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| Moonshot | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| 本地 Ollama | `http://127.0.0.1:11434/v1` | `llama3.1`、`qwen2.5` 等 |

填好后点“测试连接”验证，保存即可。API Key 明文保存在本目录 `config.json`，请勿外传。

## 配置

所有配置保存在同目录 `config.json`（首次保存设置时自动生成）：扫描间隔、引擎类型、API 参数、系统提示词等。也可以用 `python main.py --interval 1` 临时覆盖扫描间隔。

## 目录结构

```
desktop-robot/
├── main.py           # 入口
├── config.py         # 配置读写
├── monitor.py        # psutil 进程监控（Qt 信号）
├── event_log.py      # 启动/退出事件记录
├── chat_engine.py    # 对话引擎：离线应答 + OpenAI 兼容 API 适配
├── llm_worker.py     # 大模型后台调用线程
├── mode_store.py     # 对话模式（monitor / custom / autoclaw）
├── claw_bridge.py    # AutoClaw 文件桥（收件箱/回件箱）
├── main_window.py    # PySide6 主窗口（聊天 + 监控 + 托盘 + 设置 + 模式）
├── pet_window.py     # 桌面宠物窗口（动画 + 气泡 + 拖拽）
├── test_core.py / test_ui.py / test_pet.py / test_modes.py   # 自检脚本
├── requirements.txt
└── start_robot.bat   # Windows 一键启动
```

## 自检

```powershell
python test_core.py    # 监控/事件/应答/配置
python test_ui.py      # 主窗口聊天回路
python test_pet.py     # 桌面宠物
python test_modes.py   # 三种对话模式 + AutoClaw 桥
```
