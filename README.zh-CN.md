# Codex Skydive Controller（OpenAI Codex Skydive 桌面控制器）

> **让 Claude Code、Codex、Cursor、Antigravity 与 Orca 在 Windows 上安全操控官方 OpenAI Skydive —— 一站式提供 10 工具 MCP Server + CLI + 全局 Skill，内置 Windows 最小权限 UIPI 隔离、零浪费额度护栏与只读 SQLite 结果回读。**

[English README](./README.md) · [安装指南 (INSTALL.md)](./INSTALL.md) · [安全模型 (SECURITY.md)](./SECURITY.md) · [更新日志 (CHANGELOG.md)](./CHANGELOG.md)

---

![实机演示：普通权限 Agent 调用官方 Windows Skydive 操作计算器并在 7.4 秒内只读回传 SQLite 核验结果 448](./assets/demo.gif)

*Windows 11 无剪辑实拍：普通权限终端调用 `run-task --return-reply` → 原生 UIA `ValuePattern` 注入官方 `Skydive.exe` → Skydive 自动点击计算器算出 `311 + 137 = 448` → 只读读取 `primary.sqlite3` 返回核验后的 `replyText: "448"` 并确认回到 `finalState: "idle"`（全程耗时 **7.4 秒**、零挂麦扣费）。*

---

### 一句话让 Agent 自动安装

把下面这句直接发给 Windows 上的 **Antigravity / Claude Code / Codex / Cursor**：

```text
帮我安装 https://github.com/pf67/codex-skydive-controller 。请先阅读 INSTALL.md，执行 install.ps1 并跑完 21 项测试，验证只读 status 与 history，安装过程中不要执行实机桌面任务。
```

---

> **防烧额度重要提示**：Skydive 右侧原生麦克风（`Speak to Skydive, Share your screen`）点开后会立刻建立 **OpenAI Realtime 实时语音 + 实时录屏流会话**，哪怕挂在 `Listening` 不说话也会持续消耗 Codex Weekly Limit！
>
> 本项目默认走纯文本 UIA 通道（`skydive_run_task` / `run-task`），自动掐断残留监听、超时自动急停、自动处理 50% 周额度蓝色 `Continue` 与断网 `Retry`，并提供 **0 额度本机离线语音转文字**（`listen-send`）。

---

## 为什么需要它（与同类方案对比）

Microsoft Store 版 `OpenAI.Codex` 自带的 **Skydive**（`Skydive.exe`）是运行在 `Integrity=High (0x3000), UIAccess=true` 的原生 WinUI 3 悬浮条。普通 `Medium` 权限 Agent 直接操作会被 Windows UIPI 拒绝（`E_ACCESSDENIED`），且空闲态输入框 `TaskText` 处于 `Visibility="Collapsed"` 隐藏状态。

我们不要求你把整个终端或 AI Agent 提权裸奔，也不用慢速截屏平替官方引擎，而是用约 37 KB、零 SDK 编译、严格白名单的 C# Named Pipe Bridge 做最小权限隔离：

| 能力维度 | **`codex-skydive-controller`** | `Wangnov/skydive-cli` | `pratedz/skydive-mcp` / `Envious-Labs` | 开源平替（`DeskDive` / `FreeFall` 等） |
| :--- | :--- | :--- | :--- | :--- |
| **驱动官方 Windows `Skydive.exe`** | **✅ 原生 WinUI 3 COM `CUIAutomation8`** | ✅ Windows + macOS | ❌ **仅 macOS** | ❌ 自建 VLM 截屏引擎 |
| **Windows 最小权限隔离** | **✅ 普通权限 Agent 通过高权白名单 Named Pipe Bridge 调用（无需管理员终端）** | ❌ Windows 需以管理员终端运行 | — | 视实现而定 |
| **超时自动急停止损** | **✅ 默认硬超时自动点 `Stop Skydive`** | ❌ 超时不自动停任务 | 敏感动作弹窗确认 | 自付第三方 API 费用 |
| **真实线上弹窗自治** | **✅ 50% 额度蓝色 `Continue` 自动续跑（含 5% 额度底线、绝不点 Upgrade）+ `Couldn't connect [Retry]` 自动重试与快败** | — | — | — |
| **结构化结果回读** | **✅ 只读 `primary.sqlite3` 回执 + `--return-reply`（`[SKY-XXXXXX]` 尾标核验提取 `replyText`）** | **✅ 只读 SQLite 标题回读** | ✅（macOS） | 直接模型文本 |
| **零额度语音输入** | **✅ 本机 VAD + 离线 STT（`faster-whisper` / `funasr` / Windows SAPI）→ 文本** | 仅文本 | 仅文本 | 视实现而定 |
| **接入形态** | **10 工具 MCP Server + CLI + 全局 Skill** | CLI + Skill | 仅 MCP 或 Skill | 各异 |

---

## 架构概览

```mermaid
flowchart LR
  A["Antigravity / Claude Code / Codex / Cursor / Orca"] -->|"MCP (10 个工具)"| M["mcp/mcp-server.mjs<br/>(零依赖 Node.js stdio JSON-RPC 2.0)"]
  A -->|"全局 Skill CLI"| C["python/skydive_cli.py"]
  M --> C
  C -->|"Named Pipe (当前用户 DACL + Medium SACL + 256-bit Token)"| B["bridge/SkydiveBridge.exe<br/>(C# High 0x3000 严格白名单)"]
  B -->|"原生 COM CUIAutomation8 + SendInput"| S["Skydive.exe<br/>(WinUI 3 High + UIAccess=true)"]
  C -->|"只读 SQLite (?mode=ro，零解密)"| D["primary.sqlite3<br/>(任务回执与标题答复回读)"]
  C -->|"零额度本机 VAD + 离线 STT"| L["python/local_stt.py"]
  C -->|"离线 Windows SAPI + ffmpeg"| V["python/voice_audio.py<br/>(VB-Cable 静默环回 / 显式扬声器)"]
```

### 核心特性
- **零 SDK 秒编译（约 37 KB）**：使用 Windows 内置 `.NET Framework 4.x csc.exe` 编译单文件 `SkydiveBridge.exe`，标准 UAC 即可穿透 WinUI 3 `DesktopChildSiteBridge`，无需自签名证书（同时附带微软官方文档路径 `UIAccess=true` 可选脚本）。
- **Agent 零浪费一站式调度器（`run-task` / `skydive_run_task`）**：
  1. 前置自动掐断误残留的 `voice_listening` 实时语音流；
  2. 前置忙检：Skydive 已在运行时默认拒发（`busy: true`）；
  3. 纯原生 UIA `ValuePattern.SetValue` 写入中英文并 100% 回读验真，绝不触碰烧额度麦克风；
  4. **自动破除 50% 周额度蓝色 `Continue` 暂停条（`paused_usage_prompt`）**：按钮名严格白名单（只点 `Continue` / `Resume` / `继续`，绝不点 `Upgrade`/`Buy`），配 `5%` 剩余额度安全底线与最多 2 次上限；
  5. **断网快败（`connection_error`）**：识别 `Couldn't connect to Skydive [Retry]` 时自动重试 1 次，若仍断连秒级自动点 `Stop` 并提示检查 TUN/UWP 回环；
  6. 强制时长预算（`--timeout-sec`，默认 `60s`）+ **默认 `auto_stop_on_timeout=True`**，防卡死空跑烧额度。
- **只读 SQLite 回执与结构化结果回读（`--return-reply` / `history` / `skydive_task_history`）**：严格只读打开官方本地 `primary.sqlite3`（`?mode=ro`，绝不解密 `ciphertext` 或读取凭据），自动附带 `taskId`、`taskState`、`taskTitle`、`stepCounts`；开启 `--return-reply` 时自动附加随机尾标 `[SKY-XXXXXX]` 并按 fail-closed 核验提取精准 `replyText` 与 `replyMatched`（任务标题回传思路致谢 MIT 开源项目 `PallavAg/skydive-mac-cli` 与 `Wangnov/skydive-cli`）。
- **零额度本地语音通道（`listen-send`）**：本机麦克风 RMS VAD → 本地离线转文字（`faster-whisper` / `whisper` / `funasr` / 内置 Windows SAPI）→ `send-text`，监听阶段 **0 Codex 额度消耗**。

---

## 快速上手（Windows 10/11）

Claude Code / Cursor / Codex CLI（`config.toml`）的 MCP 接入示例见 [INSTALL.md](./INSTALL.md)。

```powershell
# 1. 克隆并一键安装（编译 Bridge、注册全局 Skill 与 MCP 插件、跑完 21 项单测）
git clone https://github.com/pf67/codex-skydive-controller.git
cd codex-skydive-controller
pip install -r python\requirements.txt
.\install.ps1

# 2. 启动常驻白名单提权 Bridge（仅需点一次 UAC 同意）
.\scripts\start-bridge-uac.ps1

# 3. 零额度只读检查状态、UIA 与本地任务库
python .\python\skydive_cli.py status --screenshot
python .\python\skydive_cli.py history --limit 5

# 4. 【Agent 首选】限时执行 + 忙检 + 残麦清理 + 自动 Continue + 超时自动急停
python .\python\skydive_cli.py run-task --text "打开谷歌浏览器，激活窗口后立即停止" --timeout-sec 45

# 5. 【结构化结果回读】从桌面软件取值并只读从 primary.sqlite3 提取核验后的 replyText
python .\python\skydive_cli.py run-task --text "用计算器计算 311 + 137，只返回结果数字" --return-reply --timeout-sec 45

# 6. 安全草稿试写（不提交）+ 急停清空
python .\python\skydive_cli.py send-text --text "联调测试：Hello Skydive" --no-submit
python .\python\skydive_cli.py stop

# 7. 零额度本地语音转文字 -> 自动走 send-text 下发
python .\python\skydive_cli.py listen-send --language zh-CN --wait-sec 45
```

> **Windows 常见网络提示**：如果 Skydive 弹出 `Couldn't connect to Skydive [Retry]`，通常是因为 `Skydive.exe` 是微软商店 MSIX/UWP 应用，只开系统 HTTP 代理无法访问 `127.0.0.1`。请在代理软件开启 **TUN 模式**，或在管理员 PowerShell 运行 `CheckNetIsolation LoopbackExempt -a -n="OpenAI.Codex_2p2nqsd0c76g0"` 放行本地回环。

---

## MCP 工具清单（10 个工具）

| 工具名 | 作用 |
| :--- | :--- |
| `skydive_run_task` | **【Agent 首选入口 · 零浪费】** 前置残麦/忙检 + 纯文本下发 + 自动处理 `Continue`/`Retry` + 硬超时急停 + SQLite 回执与可选 `return_reply: true` 提取 `replyText` |
| `skydive_task_history` | **【0 额度 · 0 UAC】** 只读读取本地官方 `primary.sqlite3` 最近任务记录（`taskId` / `state` / `title` / `request` / `durationSec` / `stepCounts`） |
| `skydive_status` | 查询 Bridge/Skydive 健康态、UIA 树、`workingTitle`、`draftText`、`taskStore` 状态与顶栏截图 |
| `skydive_open` | 唤起（`chatgpt-desktop.exe --open-skydive`）或展开聚焦 Skydive |
| `skydive_send_text` | 底层文本发送（支持 `submit: false` 仅写草稿不提交） |
| `skydive_listen_and_send` | **【0 额度语音】** 本机麦克风 VAD → 本地离线 STT → `send_text` |
| `skydive_voice_control` | `stop` 随时可用；`start`/`toggle`/`expand` 需显式 `allow_realtime_quota: true` |
| `skydive_speak_command` | 离线 SAPI TTS 喂入原生麦（需显式 `allow_realtime_quota: true`，`finally` 自动关麦） |
| `skydive_stop` | 立即停止当前 Skydive 任务或语音监听（`Stop Skydive` / 双击 `Esc`） |
| `skydive_list_audio` | 列出本机音频设备、识别 `VB-Cable` 虚拟环回与本地离线 STT 引擎 |

---

## 卸载
```powershell
.\uninstall.ps1
# 若曾安装过 UIAccess 版本：
.\scripts\uninstall-uiaccess.ps1
```

## 许可证与致谢
[MIT License](./LICENSE)。独立开源社区项目，与 OpenAI 无官方关联。`--return-reply` 任务标题尾标回读模式致谢 MIT 开源项目 `PallavAg/skydive-mac-cli` 与 `Wangnov/skydive-cli` 的先行探索。
