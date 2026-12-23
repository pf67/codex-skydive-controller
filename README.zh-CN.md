# Codex Skydive Controller（OpenAI Codex Skydive 桌面控制器）

> **通过文本输入、原生麦克风开关或离线 TTS 虚拟麦克风，安全、程序化地控制 Windows 版 OpenAI Codex Skydive（`Control computer` WinUI 3 悬浮条）——一站式提供受限白名单本地 UIA Bridge + CLI + MCP Server + 全局 Agent Skill。**

[English README](./README.md) · [安全模型 (SECURITY.md)](./SECURITY.md)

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
  A["Antigravity / agy CLI / Codex / Orca Bot"] -->|"MCP (7 个工具)"| M["mcp/mcp-server.mjs<br/>(Node.js stdio JSON-RPC 2.0)"]
  A -->|"全局 Skill CLI 回退"| C["python/skydive_cli.py"]
  M --> C
  C -->|"Named Pipe (当前用户 DACL + Medium SACL + 256-bit Token)"| B["bridge/SkydiveBridge.exe<br/>(C# High 0x3000 严格白名单)"]
  B -->|"原生 COM CUIAutomation8 + SendInput"| S["Skydive.exe<br/>(WinUI 3 High + UIAccess=true)"]
  C -->|"离线 Windows SAPI + ffmpeg"| V["python/voice_audio.py<br/>(VB-Cable 静默环回 / 显式扬声器)"]
  V -.->|"音频喂入麦克风"| S
```

### 核心特性
- **零 SDK 秒编译**：基于 Windows 内置 `.NET Framework 4.x csc.exe` 编译约 36 KB 单文件 `SkydiveBridge.exe`，无需 .NET SDK。
- **精准文本通道（`send-text`）**：自动展开聚焦 `TaskText`，优先走原生 UIA `ValuePattern.SetValue` 写入中英文并 100% 回读验真（失败自动回退剪贴板备份还原粘贴），支持 `--no-submit` 防误发草稿、`Enter` / `Ctrl+Enter` 提交及 `--wait-sec` 任务完成轮询。
- **原生语音通道（`voice`）**：纯 UIA `InvokePattern` 零鼠标抢占开关 Skydive 麦克风（`start` / `stop` / `toggle` / `expand`），停止时优先调用 `Stop Skydive` 彻底退出会话。
- **离线 TTS 虚拟麦直喂（`speak`）**：默认采用零网络依赖的 Windows 内置 SAPI（中文 `Microsoft Huihui Desktop` / 英文 `Microsoft Zira Desktop` + `ffmpeg` 48kHz WAV；可选 `edge_tts` 失败自动回退 SAPI）；`audio_mode="auto"` 仅在检测到真实本机环回虚拟声卡（如 `VB-Cable`）时静默直喂，自动排除 `ToDesk Virtual Audio` 等非环回设备，绝不擅自外放。
- **全局 Skill + MCP Server**：`install.ps1` 一键安装至 `~/.gemini/config/plugins/codex-skydive-controller` 与 `~/.agents/skills/codex-skydive-control`（并建立 `~/.gemini/config/skills/` Junction），让 Antigravity 桌面端、`agy` CLI 无头进程、子 Agent 以及 Codex / Orca 全部可直接调用。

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

# 安全草稿测试（仅写入不提交）+ 急停清空
python .\python\skydive_cli.py send-text --text "联调测试：Hello Skydive" --no-submit
python .\python\skydive_cli.py stop

# 下发真实任务并等待执行完成
python .\python\skydive_cli.py send-text --text "打开谷歌浏览器" --wait-sec 45

# 开关 Skydive 原生麦克风（人声直说）
python .\python\skydive_cli.py voice --action start
python .\python\skydive_cli.py voice --action stop

# 检查音频设备 / VB-Cable 就绪状态，并通过 TTS 语音通道下发指令
python .\python\skydive_cli.py list-audio
python .\python\skydive_cli.py speak --text "打开记事本" --audio-mode auto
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
