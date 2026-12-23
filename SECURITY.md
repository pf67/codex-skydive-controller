# Security Model

`codex-skydive-controller` is intentionally designed to operate **strictly within Windows' documented security boundaries (UAC & UIPI)** rather than weakening or bypassing OS controls.

## Why Elevation Is Required

Microsoft Store's `OpenAI.Codex` launches `Skydive.exe` with token integrity `High (0x3000)` and `UIAccess=true` so Skydive can control elevated desktop applications. Under Windows **User Interface Privilege Isolation (UIPI)**, standard `Medium (0x2000)` processes receive `E_ACCESSDENIED (0x80070005)` when sending `IUIAutomation` actions or `SendInput` to `Skydive.exe`.

## Defense-in-Depth Safeguards Built Into `SkydiveBridge.exe`

1. **No UAC Bypass**: The Bridge requires explicit human UAC approval (`Start-Process -Verb RunAs`) to launch at `High (0x3000)`. (An optional Microsoft-documented `UIAccess=true` installer is also provided in `scripts/install-uiaccess.ps1` with a matching atomic rollback script `scripts/uninstall-uiaccess.ps1`.)
2. **Strict Executable Whitelisting**: Before inspecting or acting on any window, `SkydiveBridge.cs` verifies via `QueryFullProcessImageName` that the target process image path matches `*\WindowsApps\OpenAI.Codex_*\app\resources\skydive\Skydive.exe` and that window classes match `WinUIDesktopWin32WindowClass` or `OpenAI.Skydive.*`. No arbitrary window click or generic elevated remote-control primitive is exposed.
3. **Narrow Semantic RPC Surface**: Only fixed high-level operations are exposed (`ping`, `status`, `open`, `send_text`, `voice_control`, `stop`, `wait_idle`, `shutdown`).
4. **Hardened Local-Only IPC**:
   - Transport is a Windows Named Pipe (`\\.\pipe\airi-skydive-bridge-<USER_SID>`) — zero TCP ports are opened.
   - Pipe SDDL restricts access strictly to the current logged-in user SID, Builtin Administrators, and SYSTEM, while setting a Medium Mandatory Label (`S:(ML;;NW;;;ME)`) so same-user Medium CLI/MCP clients can connect:
     `D:(A;;GRGW;;;{UserSid})(A;;GA;;;BA)(A;;GA;;;SY)S:(ML;;NW;;;ME)`
   - Every JSON request must include a per-session 256-bit random Bearer Token stored in `%LOCALAPPDATA%\AIRI\skydive-bridge\session.json` with a user-private NTFS ACL (deleted on clean shutdown).
5. **Explicit Speaker Opt-In for TTS**: Under default `audio_mode="auto"`, TTS voice injection refuses to play over physical speakers when no local-loopback virtual audio cable (e.g., VB-Cable) is installed.
