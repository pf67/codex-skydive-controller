# Codex Skydive Controller（OpenAI Codex Skydive 桌面控制器）

> **通过文本输入、原生麦克风开关或离线 TTS 虚拟麦克风，安全、程序化地控制 Windows 版 OpenAI Codex Skydive（`Control computer` WinUI 3 悬浮条）——一站式提供受限白名单本地 UIA Bridge + CLI + MCP Server + 全局 Agent Skill。**

[English README](./README.md) · [安全模型 (SECURITY.md)](./SECURITY.md)

---

> **防烧额度重要提示**：Skydive 右侧原生麦克风（`Speak to Skydive, Share your screen`）并非本地听写，点开后会立刻建立 **OpenAI Realtime 实时语音 + 实时录屏流会话**，哪怕挂在 `Listening` 不说话也会持续消耗 Codex Weekly Limit！
>
> 日常语音交互请使用 **`listen-send`（MCP：`skydive_listen_and_send`）**：由本机麦克风 VAD 录音 + 100% 本地离线语音转文字（`faster-whisper` / `whisper` / `funasr` / 内置 Windows SAPI）后再走 `send-text` 一次性发给 Skydive，**监听和停顿阶段 0 额度消耗**。原生 `voice start` 与 `speak` 已默认加装 `--allow-realtime-quota` 防误触护栏，且 `speak` 播完后在 `finally` 中强制自动关麦。

---

## 为什么需要这个项目？

Microsoft Store 版 `OpenAI.Codex` 自带的 **Skydive**（`Skydive.exe`）是原生 **WinUI 3 + Swift** 悬浮条，运行在 `Integrity=High (0x3000), UIAccess=true`。直接用常规桌面自动化脚本操作它通常会遇到两个坑：

1. **Windows UIPI `E_ACCESSDENIED`**：普通 `Medium (0x2000)` 权限进程调用 COM `IUIAutomation` 或 `SendInput` 会被系统直接拒绝。
2. **空闲态输入框折叠隐藏**：在官方 `Skydive.xaml` 中，真正的输入框 `TaskText` 默认 `Visibility="Collapsed"`，空闲态 UIA 树里只有 `Rest`（`Control computer`）和 `Mic`（`Speak to Skydive`）两个按钮。只有对 `Rest` 调用 `InvokePattern`（或发送 `Ctrl+Shift+Space`）展开后，才会出现支持原生 **`IUIAutomationValuePattern.SetValue()`** 的标准 `Edit` 控件。

**实机验证结论**：只需经用户点击一次标准 UAC 启动普通管理员权限（`High 0x3000`）的受限白名单 C# Bridge（原生 COM `CUIAutomation8`），即可直接穿透 WinUI 3 `DesktopChildSiteBridge` 完成全部读写与交互，**无需安装自签名 `UIAccess` 证书**（同时也内置了微软官方文档路径的 `UIAccess=true` 一键安装与原子回滚脚本作为备选）。

---

## 架构概览

```mermaid
flowchart LR
  A["Antigravity / agy CLI / Codex / Orca Bot"] -->|"MCP (10 个工具)"| M["mcp/mcp-server.mjs<br/>(Node.js stdio JSON-RPC 2.0)"]
  A -->|"全局 Skill CLI 回退"| C["python/skydive_cli.py"]
  M --> C
  C -->|"Named Pipe (当前用户 DACL + Medium SACL + 256-bit Token)"| B["bridge/SkydiveBridge.exe<br/>(C# High 0x3000 严格白名单)"]
  B -->|"原生 COM CUIAutomation8 + SendInput"| S["Skydive.exe<br/>(WinUI 3 High + UIAccess=true)"]
  C -->|"只读 SQLite (?mode=ro)"| D["primary.sqlite3<br/>(任务回执与标题答复回读)"]
  C -->|"离线 Windows SAPI + ffmpeg"| V["python/voice_audio.py<br/>(VB-Cable 静默环回 / 显式扬声器)"]
  V -.->|"音频喂入麦克风"| S
```

### 核心特性
- **零 SDK 秒编译**：基于 Windows 内置 `.NET Framework 4.x csc.exe` 编译约 36 KB 单文件 `SkydiveBridge.exe`，无需 .NET SDK。
- **精准文本通道（`send-text`）**：自动展开聚焦 `TaskText`，优先走原生 UIA `ValuePattern.SetValue` 写入中英文并 100% 回读验真（失败自动回退剪贴板备份还原粘贴），支持 `--no-submit` 防误发草稿、`Enter` / `Ctrl+Enter` 提交及 `--wait-sec` 任务完成轮询。
- **Agent 零浪费一站式调度器（`run-task` / MCP `skydive_run_task`）**：专为 AI Agent 自主操控 Skydive 打造，自动落实 6 道防浪费与防卡死护栏：
  1. 前置自动掐断任何误残留的 `voice_listening` 实时语音流；
  2. 前置忙检：Skydive 已在运行时默认拒发（`busy: true`），避免重复派发叠加计费；
  3. 仅走原生 UIA `ValuePattern` 文本提交，绝不触碰烧额度的原生语音模式；
  4. **自动破除周额度蓝色 `Continue` 暂停条（`paused_usage_prompt`）**：默认自动点击白名单 `Continue` / `Resume`（绝不点 `Upgrade`/`Buy`），配 `5%` 剩余周额度底线与最多 2 次上限；
  5. **断网快败（`connection_error`）**：识别 `Couldn't connect to Skydive [Retry]` 时自动重试 1 次，若仍断连立即自动点 `Stop` 快速退出并提示检查 TUN/UWP 回环，不傻等超时；
  6. 强制时长预算（`--timeout-sec`，默认 `60s`）+ **默认 `auto_stop_on_timeout=True`**，一旦 Skydive 卡死或循环超时立刻强点 `Stop Skydive` 止损！
- **只读 SQLite 任务回执与结构化答复回读（`--return-reply` / `history` / `skydive_task_history`）**：严格只读打开官方本地 `primary.sqlite3`（`?mode=ro`，绝不解密 `ciphertext` 或读取凭据），每次 `run-task` 自动附带 `taskId`、`taskState`、`taskTitle`、`stepCounts`；开启 `--return-reply`（`return_reply: true`，任务标题回传思路致谢 MIT 开源项目 `PallavAg/skydive-mac-cli` 与 `Wangnov/skydive-cli`）时，自动附带随机尾标 `[SKY-XXXXXX]` 并按 fail-closed 校验提取精准的 `replyText` 与 `replyMatched`！
- **零额度本地语音通道（`listen-send`）**：本机麦克风 RMS VAD 自动起停录音（或直接传入音频文件）→ 100% 本机离线转文字（支持 `faster-whisper` GPU/CPU、`whisper`、`funasr` 及零依赖内置 Windows SAPI）→ 自动走 `send-text` 提交，监听阶段 **0 Codex 额度消耗**。
- **原生 Realtime 语音防烧额度护栏（`voice` / `speak`）**：开启 Skydive 原生麦克风需显式传 `--allow-realtime-quota`（`allow_realtime_quota: true`）防止误烧周额度；`speak` 播完默认在 `try/finally` 中自动点击 `Stop Skydive` 彻底关麦。
- **全局 Skill + MCP Server**：`install.ps1` 一键安装至 `~/.gemini/config/plugins/codex-skydive-controller` 与 `~/.agents/skills/codex-skydive-control`（并建立 `~/.gemini/config/skills/` Junction），暴露 10 个 MCP 工具（首选 `skydive_run_task` 与 `skydive_task_history`），让 Antigravity 桌面端、`agy` CLI、子 Agent 以及 Codex / Orca 全部可直接调用。

---

## 快速上手（Windows 10/11）

### 1. 克隆并一键安装
```powershell
git clone https://github.com/pf67/codex-skydive-controller.git
cd codex-skydive-controller
pip install -r python/requirements.txt
.\install.ps1
```

### 2. 启动受限提权 Bridge（需点一次 UAC 同意）
```powershell
.\scripts\start-bridge-uac.ps1
```

### 3. 常用命令示例
```powershell
# 查看状态、UIA 连通性与顶栏截图
python .\python\skydive_cli.py status --screenshot

# 【Agent 自主调度首选】限时执行 + 忙检 + 残麦自动清理 + 超时自动急停止损
python .\python\skydive_cli.py run-task --text "打开谷歌浏览器，激活窗口后立即停止" --timeout-sec 45

# 【结构化结果回读】让 Skydive 查询桌面应用数据并只读从 primary.sqlite3 提取核验后的 replyText
python .\python\skydive_cli.py run-task --text "用计算器计算 311 + 137，只返回结果数字" --return-reply --timeout-sec 45

# 【零额度 · 无需 UAC】只读查询最近官方 Skydive 任务历史与耗时
python .\python\skydive_cli.py history --limit 10

# 安全草稿测试（仅写入不提交）+ 急停清空
python .\python\skydive_cli.py send-text --text "联调测试：Hello Skydive" --no-submit
python .\python\skydive_cli.py stop

# 【推荐】零额度本地语音转文字 -> 自动走 send-text 下发（监听 0 消耗！）
python .\python\skydive_cli.py listen-send --language zh-CN --wait-sec 45

# 原生 Realtime 语音麦克风（⚠️ 挂机监听会扣周额度，需显式 --allow-realtime-quota）
python .\python\skydive_cli.py voice --action start --allow-realtime-quota
python .\python\skydive_cli.py voice --action stop

# 检查音频设备、VB-Cable 与本地零额度 STT 引擎就绪状态
python .\python\skydive_cli.py list-audio
python .\python\skydive_cli.py speak --text "打开记事本" --audio-mode auto --allow-realtime-quota
```

> **静默 TTS 虚拟麦提示**：如需零外放将 Agent 合成语音喂给 Skydive，安装免费虚拟声卡 `winget install VB-Audio.VirtualCable`，并将 Skydive / 系统录音设备设为 `CABLE Output` 即可（驱动会自动识别 `CABLE Input` / `CABLE Output`）。

---

## 卸载
```powershell
.\uninstall.ps1
# 若曾安装过 UIAccess 版本：
.\scripts\uninstall-uiaccess.ps1
```

## 许可证
[MIT](./LICENSE)
