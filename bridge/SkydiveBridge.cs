using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace Airi.SkydiveBridge
{
    #region Native COM UIAutomation (exact vtable indices from Windows SDK 10.0.26100.0 UIAutomationClient.h)

    [ComImport, Guid("E22AD333-B25F-460C-83D0-0581107395C9")]
    internal class CUIAutomation8
    {
    }

    [StructLayout(LayoutKind.Sequential)]
    internal struct TagPoint
    {
        public int x;
        public int y;
    }

    [StructLayout(LayoutKind.Sequential)]
    internal struct TagRect
    {
        public int left;
        public int top;
        public int right;
        public int bottom;
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("30CBE57D-D9D0-452A-AB13-7AC5AC4825EE")]
    internal interface IUIAutomation
    {
        // [3] CompareElements
        int CompareElements(IUIAutomationElement el1, IUIAutomationElement el2);
        // [4] CompareRuntimeIds
        int CompareRuntimeIds(IntPtr runtimeId1, IntPtr runtimeId2);
        // [5] GetRootElement
        IUIAutomationElement GetRootElement();
        // [6] ElementFromHandle
        IUIAutomationElement ElementFromHandle(IntPtr hwnd);
        // [7] ElementFromPoint
        IUIAutomationElement ElementFromPoint(TagPoint pt);
        // [8] GetFocusedElement
        IUIAutomationElement GetFocusedElement();
        // [9..13] BuildCache + CreateTreeWalker
        void _slot09();
        void _slot10();
        void _slot11();
        void _slot12();
        void _slot13();
        // [14] get_ControlViewWalker
        IUIAutomationTreeWalker ControlViewWalker { get; }
        // [15] get_ContentViewWalker
        IUIAutomationTreeWalker ContentViewWalker { get; }
        // [16] get_RawViewWalker
        IUIAutomationTreeWalker RawViewWalker { get; }
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("4042C624-389C-4AFC-A630-9DF854A541FC")]
    internal interface IUIAutomationTreeWalker
    {
        // [3] GetParentElement
        IUIAutomationElement GetParentElement(IUIAutomationElement element);
        // [4] GetFirstChildElement
        IUIAutomationElement GetFirstChildElement(IUIAutomationElement element);
        // [5] GetLastChildElement
        IUIAutomationElement GetLastChildElement(IUIAutomationElement element);
        // [6] GetNextSiblingElement
        IUIAutomationElement GetNextSiblingElement(IUIAutomationElement element);
        // [7] GetPreviousSiblingElement
        IUIAutomationElement GetPreviousSiblingElement(IUIAutomationElement element);
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("D22108AA-8AC5-49A5-837B-37BBB3D7591E")]
    internal interface IUIAutomationElement
    {
        // [3] SetFocus
        void SetFocus();
        // [4..15]
        void _slot04();
        void _slot05();
        void _slot06();
        void _slot07();
        void _slot08();
        void _slot09();
        void _slot10();
        void _slot11();
        void _slot12();
        void _slot13();
        void _slot14();
        void _slot15();
        // [16] GetCurrentPattern
        [return: MarshalAs(UnmanagedType.IUnknown)]
        object GetCurrentPattern(int patternId);
        // [17..19]
        void _slot17();
        void _slot18();
        void _slot19();
        // [20] get_CurrentProcessId
        int CurrentProcessId { get; }
        // [21] get_CurrentControlType
        int CurrentControlType { get; }
        // [22] get_CurrentLocalizedControlType
        string CurrentLocalizedControlType { [return: MarshalAs(UnmanagedType.BStr)] get; }
        // [23] get_CurrentName
        string CurrentName { [return: MarshalAs(UnmanagedType.BStr)] get; }
        // [24] get_CurrentAcceleratorKey
        string CurrentAcceleratorKey { [return: MarshalAs(UnmanagedType.BStr)] get; }
        // [25] get_CurrentAccessKey
        string CurrentAccessKey { [return: MarshalAs(UnmanagedType.BStr)] get; }
        // [26] get_CurrentHasKeyboardFocus
        int CurrentHasKeyboardFocus { get; }
        // [27] get_CurrentIsKeyboardFocusable
        int CurrentIsKeyboardFocusable { get; }
        // [28] get_CurrentIsEnabled
        int CurrentIsEnabled { get; }
        // [29] get_CurrentAutomationId
        string CurrentAutomationId { [return: MarshalAs(UnmanagedType.BStr)] get; }
        // [30] get_CurrentClassName
        string CurrentClassName { [return: MarshalAs(UnmanagedType.BStr)] get; }
        // [31] get_CurrentHelpText
        string CurrentHelpText { [return: MarshalAs(UnmanagedType.BStr)] get; }
        // [32] get_CurrentCulture
        int CurrentCulture { get; }
        // [33] get_CurrentIsControlElement
        int CurrentIsControlElement { get; }
        // [34] get_CurrentIsContentElement
        int CurrentIsContentElement { get; }
        // [35] get_CurrentIsPassword
        int CurrentIsPassword { get; }
        // [36] get_CurrentNativeWindowHandle
        IntPtr CurrentNativeWindowHandle { get; }
        // [37] get_CurrentItemType
        string CurrentItemType { [return: MarshalAs(UnmanagedType.BStr)] get; }
        // [38] get_CurrentIsOffscreen
        int CurrentIsOffscreen { get; }
        // [39] get_CurrentOrientation
        int CurrentOrientation { get; }
        // [40] get_CurrentFrameworkId
        string CurrentFrameworkId { [return: MarshalAs(UnmanagedType.BStr)] get; }
        // [41] get_CurrentIsRequiredForForm
        int CurrentIsRequiredForForm { get; }
        // [42] get_CurrentItemStatus
        string CurrentItemStatus { [return: MarshalAs(UnmanagedType.BStr)] get; }
        // [43] get_CurrentBoundingRectangle
        TagRect CurrentBoundingRectangle { get; }
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("FB377FBE-8EA6-46D5-9C73-6499642D3059")]
    internal interface IUIAutomationInvokePattern
    {
        void Invoke();
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("A94CD8B1-0844-4CD6-9D2D-640537AB39E9")]
    internal interface IUIAutomationValuePattern
    {
        void SetValue([MarshalAs(UnmanagedType.BStr)] string val);
        string CurrentValue { [return: MarshalAs(UnmanagedType.BStr)] get; }
        int CurrentIsReadOnly { get; }
    }

    #endregion

    #region Win32 Interop

    internal static class Native
    {
        public const int UIA_InvokePatternId = 10000;
        public const int UIA_ValuePatternId = 10002;

        public const uint PROCESS_QUERY_LIMITED_INFORMATION = 0x1000;
        public const uint TOKEN_QUERY = 0x0008;

        public const uint INPUT_MOUSE = 0;
        public const uint INPUT_KEYBOARD = 1;
        public const uint MOUSEEVENTF_MOVE = 0x0001;
        public const uint MOUSEEVENTF_LEFTDOWN = 0x0002;
        public const uint MOUSEEVENTF_LEFTUP = 0x0004;
        public const uint MOUSEEVENTF_ABSOLUTE = 0x8000;
        public const uint MOUSEEVENTF_VIRTUALDESK = 0x4000;
        public const uint KEYEVENTF_KEYUP = 0x0002;

        public const ushort VK_BACK = 0x08;
        public const ushort VK_RETURN = 0x0D;
        public const ushort VK_SHIFT = 0x10;
        public const ushort VK_CONTROL = 0x11;
        public const ushort VK_ESCAPE = 0x1B;
        public const ushort VK_SPACE = 0x20;
        public const ushort VK_A = 0x41;
        public const ushort VK_V = 0x56;

        public const int SM_XVIRTUALSCREEN = 76;
        public const int SM_YVIRTUALSCREEN = 77;
        public const int SM_CXVIRTUALSCREEN = 78;
        public const int SM_CYVIRTUALSCREEN = 79;

        public const uint PIPE_ACCESS_DUPLEX = 0x00000003;
        public const uint PIPE_TYPE_BYTE = 0x00000000;
        public const uint PIPE_READMODE_BYTE = 0x00000000;
        public const uint PIPE_WAIT = 0x00000000;
        public const uint PIPE_UNLIMITED_INSTANCES = 255;

        public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

        [StructLayout(LayoutKind.Sequential)]
        public struct RECT { public int Left, Top, Right, Bottom; }

        [StructLayout(LayoutKind.Sequential)]
        public struct POINT { public int X, Y; }

        [StructLayout(LayoutKind.Sequential)]
        public struct SECURITY_ATTRIBUTES
        {
            public int nLength;
            public IntPtr lpSecurityDescriptor;
            public bool bInheritHandle;
        }

        [StructLayout(LayoutKind.Sequential)]
        public struct INPUT
        {
            public uint type;
            public InputUnion U;
        }

        [StructLayout(LayoutKind.Explicit)]
        public struct InputUnion
        {
            [FieldOffset(0)] public MOUSEINPUT mi;
            [FieldOffset(0)] public KEYBDINPUT ki;
            [FieldOffset(0)] public HARDWAREINPUT hi;
        }

        [StructLayout(LayoutKind.Sequential)]
        public struct MOUSEINPUT
        {
            public int dx;
            public int dy;
            public uint mouseData;
            public uint dwFlags;
            public uint time;
            public IntPtr dwExtraInfo;
        }

        [StructLayout(LayoutKind.Sequential)]
        public struct KEYBDINPUT
        {
            public ushort wVk;
            public ushort wScan;
            public uint dwFlags;
            public uint time;
            public IntPtr dwExtraInfo;
        }

        [StructLayout(LayoutKind.Sequential)]
        public struct HARDWAREINPUT
        {
            public uint uMsg;
            public ushort wParamL;
            public ushort wParamH;
        }

        [DllImport("kernel32.dll", SetLastError = true)]
        public static extern IntPtr OpenProcess(uint dwDesiredAccess, bool bInheritHandle, uint dwProcessId);

        [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        public static extern bool QueryFullProcessImageName(IntPtr hProcess, uint dwFlags, StringBuilder lpExeName, ref uint lpdwSize);

        [DllImport("kernel32.dll", SetLastError = true)]
        public static extern bool CloseHandle(IntPtr hObject);

        [DllImport("advapi32.dll", SetLastError = true)]
        public static extern bool OpenProcessToken(IntPtr ProcessHandle, uint DesiredAccess, out IntPtr TokenHandle);

        [DllImport("advapi32.dll", SetLastError = true)]
        public static extern bool GetTokenInformation(IntPtr TokenHandle, int TokenInformationClass, IntPtr TokenInformation, uint TokenInformationLength, out uint ReturnLength);

        [DllImport("advapi32.dll")]
        public static extern IntPtr GetSidSubAuthorityCount(IntPtr pSid);

        [DllImport("advapi32.dll")]
        public static extern IntPtr GetSidSubAuthority(IntPtr pSid, uint nSubAuthority);

        [DllImport("advapi32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        public static extern bool ConvertStringSecurityDescriptorToSecurityDescriptor(
            string StringSecurityDescriptor, uint StringSDRevision, out IntPtr SecurityDescriptor, out uint SecurityDescriptorSize);

        [DllImport("kernel32.dll", SetLastError = true)]
        public static extern IntPtr LocalFree(IntPtr hMem);

        [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        public static extern Microsoft.Win32.SafeHandles.SafePipeHandle CreateNamedPipe(
            string lpName,
            uint dwOpenMode,
            uint dwPipeMode,
            uint nMaxInstances,
            uint nOutBufferSize,
            uint nInBufferSize,
            uint nDefaultTimeOut,
            ref SECURITY_ATTRIBUTES lpSecurityAttributes);

        [DllImport("user32.dll")]
        public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

        [DllImport("user32.dll")]
        public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        public static extern int GetClassName(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        public static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);

        [DllImport("user32.dll")]
        public static extern bool IsWindowVisible(IntPtr hWnd);

        [DllImport("user32.dll")]
        public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);

        [DllImport("user32.dll")]
        public static extern int GetWindowLong(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll")]
        public static extern bool GetCursorPos(out POINT lpPoint);

        [DllImport("user32.dll")]
        public static extern bool SetCursorPos(int X, int Y);

        [DllImport("user32.dll")]
        public static extern int GetSystemMetrics(int nIndex);

        [DllImport("user32.dll", SetLastError = true)]
        public static extern uint SendInput(uint nInputs, INPUT[] pInputs, int cbSize);

        [DllImport("user32.dll")]
        public static extern bool SetProcessDPIAware();

        public static Dictionary<string, object> InspectToken(uint pid)
        {
            var res = new Dictionary<string, object>();
            res["pid"] = (int)pid;
            IntPtr hProc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid);
            if (hProc == IntPtr.Zero)
            {
                res["error"] = "OpenProcess failed: " + Marshal.GetLastWin32Error();
                return res;
            }
            try
            {
                StringBuilder sb = new StringBuilder(1024);
                uint sz = (uint)sb.Capacity;
                if (QueryFullProcessImageName(hProc, 0, sb, ref sz))
                {
                    res["imagePath"] = sb.ToString();
                }

                IntPtr hTok;
                if (OpenProcessToken(hProc, TOKEN_QUERY, out hTok))
                {
                    try
                    {
                        IntPtr buf = Marshal.AllocHGlobal(256);
                        try
                        {
                            uint rl;
                            if (GetTokenInformation(hTok, 25 /* TokenIntegrityLevel */, buf, 256, out rl))
                            {
                                IntPtr pSid = Marshal.ReadIntPtr(buf);
                                byte count = Marshal.ReadByte(GetSidSubAuthorityCount(pSid));
                                uint rid = (uint)Marshal.ReadInt32(GetSidSubAuthority(pSid, (uint)(count - 1)));
                                res["integrityRid"] = string.Format("0x{0:X4}", rid);
                                res["integrityName"] = rid >= 0x4000 ? "System" : (rid >= 0x3000 ? "High" : (rid >= 0x2010 ? "Medium+UIAccess" : (rid >= 0x2000 ? "Medium" : "Low")));
                            }
                            if (GetTokenInformation(hTok, 26 /* TokenUIAccess */, buf, 4, out rl))
                            {
                                res["uiAccess"] = Marshal.ReadInt32(buf) != 0;
                            }
                            if (GetTokenInformation(hTok, 20 /* TokenElevation */, buf, 4, out rl))
                            {
                                res["elevated"] = Marshal.ReadInt32(buf) != 0;
                            }
                        }
                        finally { Marshal.FreeHGlobal(buf); }
                    }
                    finally { CloseHandle(hTok); }
                }
            }
            finally { CloseHandle(hProc); }
            return res;
        }

        public static void ClickScreenPoint(int x, int y, bool restoreCursor)
        {
            POINT prev;
            bool hadPrev = GetCursorPos(out prev);

            int vx = GetSystemMetrics(SM_XVIRTUALSCREEN);
            int vy = GetSystemMetrics(SM_YVIRTUALSCREEN);
            int vw = Math.Max(1, GetSystemMetrics(SM_CXVIRTUALSCREEN));
            int vh = Math.Max(1, GetSystemMetrics(SM_CYVIRTUALSCREEN));

            int nx = (int)Math.Round(((double)(x - vx) * 65535.0) / Math.Max(1, vw - 1));
            int ny = (int)Math.Round(((double)(y - vy) * 65535.0) / Math.Max(1, vh - 1));

            INPUT[] inputs = new INPUT[3];
            inputs[0].type = INPUT_MOUSE;
            inputs[0].U.mi = new MOUSEINPUT { dx = nx, dy = ny, dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK };
            inputs[1].type = INPUT_MOUSE;
            inputs[1].U.mi = new MOUSEINPUT { dx = nx, dy = ny, dwFlags = MOUSEEVENTF_LEFTDOWN | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK };
            inputs[2].type = INPUT_MOUSE;
            inputs[2].U.mi = new MOUSEINPUT { dx = nx, dy = ny, dwFlags = MOUSEEVENTF_LEFTUP | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK };

            SendInput((uint)inputs.Length, inputs, Marshal.SizeOf(typeof(INPUT)));
            Thread.Sleep(45);

            if (restoreCursor && hadPrev)
            {
                SetCursorPos(prev.X, prev.Y);
            }
        }

        public static void SendKeyChord(ushort[] vks)
        {
            List<INPUT> list = new List<INPUT>();
            for (int i = 0; i < vks.Length; i++)
            {
                INPUT inp = new INPUT();
                inp.type = INPUT_KEYBOARD;
                inp.U.ki = new KEYBDINPUT { wVk = vks[i], dwFlags = 0 };
                list.Add(inp);
            }
            for (int i = vks.Length - 1; i >= 0; i--)
            {
                INPUT inp = new INPUT();
                inp.type = INPUT_KEYBOARD;
                inp.U.ki = new KEYBDINPUT { wVk = vks[i], dwFlags = KEYEVENTF_KEYUP };
                list.Add(inp);
            }
            SendInput((uint)list.Count, list.ToArray(), Marshal.SizeOf(typeof(INPUT)));
        }
    }

    #endregion

    internal sealed class SkydiveWindowInfo
    {
        public IntPtr Hwnd;
        public string ClassName;
        public string Title;
        public bool Visible;
        public int Left, Top, Width, Height;
        public int ExStyle;
    }

    internal sealed class UiNodeInfo
    {
        public IUIAutomationElement Element;
        public string AutomationId;
        public string Name;
        public string ClassName;
        public string ControlTypeName;
        public int ControlType;
        public string HelpText;
        public string Value;
        public bool Enabled;
        public bool Focusable;
        public bool HasFocus;
        public bool Offscreen;
        public int Left, Top, Width, Height;

        public Dictionary<string, object> ToDict()
        {
            var d = new Dictionary<string, object>();
            d["automationId"] = AutomationId ?? "";
            d["name"] = Name ?? "";
            d["className"] = ClassName ?? "";
            d["controlType"] = ControlType;
            d["localizedType"] = ControlTypeName ?? "";
            d["enabled"] = Enabled;
            d["focusable"] = Focusable;
            d["hasFocus"] = HasFocus;
            d["offscreen"] = Offscreen;
            if (!string.IsNullOrEmpty(Value)) d["value"] = Value;
            if (!string.IsNullOrEmpty(HelpText)) d["helpText"] = HelpText;
            var r = new Dictionary<string, object>();
            r["left"] = Left; r["top"] = Top; r["width"] = Width; r["height"] = Height;
            d["rect"] = r;
            return d;
        }
    }

    internal sealed class SkydiveSnapshot
    {
        public int SkydivePid;
        public string SkydiveImagePath;
        public Dictionary<string, object> SkydiveToken;
        public List<SkydiveWindowInfo> Windows = new List<SkydiveWindowInfo>();
        public List<UiNodeInfo> Nodes = new List<UiNodeInfo>();
        public bool UiaAccessible;
        public string UiaError;
        public string State;
        public string WorkingTitle;
        public string DraftText;
        public SkydiveWindowInfo OverlayPillWindow;
        public SkydiveWindowInfo MainWinUiWindow;
        public Dictionary<string, UiNodeInfo> KeyControls = new Dictionary<string, UiNodeInfo>(StringComparer.OrdinalIgnoreCase);
    }

    internal sealed class SkydiveController
    {
        private readonly IUIAutomation _uia;
        private readonly string _captureDir;

        public SkydiveController(string captureDir)
        {
            _captureDir = captureDir;
            Directory.CreateDirectory(_captureDir);
            _uia = (IUIAutomation)new CUIAutomation8();
        }

        /// <summary>
        /// Strict security whitelist: only permits interaction with OpenAI Codex's Skydive.exe binary.
        /// </summary>
        public int FindWhitelistedSkydivePid(out string verifiedPath)
        {
            verifiedPath = null;
            Process[] procs = Process.GetProcessesByName("Skydive");
            for (int i = 0; i < procs.Length; i++)
            {
                uint pid = (uint)procs[i].Id;
                IntPtr h = Native.OpenProcess(Native.PROCESS_QUERY_LIMITED_INFORMATION, false, pid);
                if (h == IntPtr.Zero) continue;
                try
                {
                    StringBuilder sb = new StringBuilder(1024);
                    uint sz = (uint)sb.Capacity;
                    if (Native.QueryFullProcessImageName(h, 0, sb, ref sz))
                    {
                        string path = sb.ToString();
                        string lower = path.ToLowerInvariant();
                        if (lower.EndsWith("\\skydive.exe") && lower.Contains("\\windowsapps\\openai.codex_"))
                        {
                            verifiedPath = path;
                            return (int)pid;
                        }
                    }
                }
                finally { Native.CloseHandle(h); }
            }
            return 0;
        }

        private List<SkydiveWindowInfo> EnumSkydiveWindows(int targetPid)
        {
            var list = new List<SkydiveWindowInfo>();
            Native.EnumWindows(delegate(IntPtr hwnd, IntPtr lp)
            {
                uint pid;
                Native.GetWindowThreadProcessId(hwnd, out pid);
                if ((int)pid == targetPid)
                {
                    StringBuilder cls = new StringBuilder(256);
                    Native.GetClassName(hwnd, cls, 256);
                    StringBuilder txt = new StringBuilder(256);
                    Native.GetWindowText(hwnd, txt, 256);
                    Native.RECT r;
                    Native.GetWindowRect(hwnd, out r);
                    int ex = Native.GetWindowLong(hwnd, -20);
                    string clsStr = cls.ToString();
                    // Strict window-class whitelist
                    if (clsStr == "WinUIDesktopWin32WindowClass" || clsStr.StartsWith("OpenAI.Skydive."))
                    {
                        list.Add(new SkydiveWindowInfo
                        {
                            Hwnd = hwnd,
                            ClassName = clsStr,
                            Title = txt.ToString(),
                            Visible = Native.IsWindowVisible(hwnd),
                            Left = r.Left,
                            Top = r.Top,
                            Width = r.Right - r.Left,
                            Height = r.Bottom - r.Top,
                            ExStyle = ex
                        });
                    }
                }
                return true;
            }, IntPtr.Zero);
            return list;
        }

        private void WalkUia(IUIAutomationTreeWalker walker, IUIAutomationElement el, int depth, List<UiNodeInfo> acc)
        {
            if (el == null || depth > 14 || acc.Count > 250) return;
            UiNodeInfo node = new UiNodeInfo();
            node.Element = el;
            try
            {
                node.AutomationId = SafeStr(delegate { return el.CurrentAutomationId; });
                node.Name = SafeStr(delegate { return el.CurrentName; });
                node.ClassName = SafeStr(delegate { return el.CurrentClassName; });
                node.ControlType = SafeInt(delegate { return el.CurrentControlType; });
                node.ControlTypeName = SafeStr(delegate { return el.CurrentLocalizedControlType; });
                node.HelpText = SafeStr(delegate { return el.CurrentHelpText; });
                node.Enabled = SafeInt(delegate { return el.CurrentIsEnabled; }) != 0;
                node.Focusable = SafeInt(delegate { return el.CurrentIsKeyboardFocusable; }) != 0;
                node.HasFocus = SafeInt(delegate { return el.CurrentHasKeyboardFocus; }) != 0;
                node.Offscreen = SafeInt(delegate { return el.CurrentIsOffscreen; }) != 0;
                TagRect tr = el.CurrentBoundingRectangle;
                node.Left = tr.left;
                node.Top = tr.top;
                node.Width = Math.Max(0, tr.right - tr.left);
                node.Height = Math.Max(0, tr.bottom - tr.top);

                // Read ValuePattern if Edit / TextBox
                if (node.ControlType == 50004 /* Edit */ || string.Equals(node.AutomationId, "TaskText", StringComparison.OrdinalIgnoreCase))
                {
                    try
                    {
                        object patObj = el.GetCurrentPattern(Native.UIA_ValuePatternId);
                        IUIAutomationValuePattern vp = patObj as IUIAutomationValuePattern;
                        if (vp != null) node.Value = vp.CurrentValue;
                    }
                    catch { }
                }
                acc.Add(node);
            }
            catch
            {
                return;
            }

            IUIAutomationElement child = null;
            try { child = walker.GetFirstChildElement(el); }
            catch { return; }

            int siblings = 0;
            while (child != null && siblings < 80 && acc.Count < 250)
            {
                WalkUia(walker, child, depth + 1, acc);
                try { child = walker.GetNextSiblingElement(child); }
                catch { break; }
                siblings++;
            }
        }

        private static string SafeStr(Func<string> fn)
        {
            try { return fn() ?? ""; }
            catch { return ""; }
        }

        private static int SafeInt(Func<int> fn)
        {
            try { return fn(); }
            catch { return 0; }
        }

        public SkydiveSnapshot Inspect()
        {
            SkydiveSnapshot snap = new SkydiveSnapshot();
            string imgPath;
            int pid = FindWhitelistedSkydivePid(out imgPath);
            snap.SkydivePid = pid;
            snap.SkydiveImagePath = imgPath;
            if (pid == 0)
            {
                snap.State = "not_running";
                return snap;
            }

            snap.SkydiveToken = Native.InspectToken((uint)pid);
            snap.Windows = EnumSkydiveWindows(pid);

            for (int i = 0; i < snap.Windows.Count; i++)
            {
                SkydiveWindowInfo w = snap.Windows[i];
                if (w.ClassName == "OpenAI.Skydive.Overlay" && w.Visible && w.Width > 40 && w.Height > 20)
                {
                    snap.OverlayPillWindow = w;
                }
                if (w.ClassName == "WinUIDesktopWin32WindowClass" && w.Visible && w.Width > 100 && w.Height > 40)
                {
                    if (snap.MainWinUiWindow == null || w.Title == "Skydive")
                    {
                        snap.MainWinUiWindow = w;
                    }
                }
            }

            // Probe UIA across visible WinUI windows of Skydive
            List<string> errors = new List<string>();
            int semanticNodesFound = 0;
            for (int i = 0; i < snap.Windows.Count; i++)
            {
                SkydiveWindowInfo w = snap.Windows[i];
                if (!w.Visible || w.Width <= 0 || w.Height <= 0) continue;
                // Ignore minimized offscreen taskbar proxy windows (-32000, -32000) so system Close button never pollutes XAML controls
                if (w.ClassName.StartsWith("OpenAI.Skydive.Taskbar.") || w.Left <= -10000 || w.Top <= -10000) continue;
                try
                {
                    IUIAutomationElement rootEl = _uia.ElementFromHandle(w.Hwnd);
                    if (rootEl != null)
                    {
                        WalkUia(_uia.ControlViewWalker, rootEl, 0, snap.Nodes);
                    }
                }
                catch (Exception ex)
                {
                    errors.Add(string.Format("0x{0:X}:{1}", w.Hwnd.ToInt64(), ex.Message));
                }
            }

            // Also test ElementFromPoint on the visible pill to explicitly verify UIPI access
            if (snap.OverlayPillWindow != null || snap.MainWinUiWindow != null)
            {
                SkydiveWindowInfo refWin = snap.OverlayPillWindow ?? snap.MainWinUiWindow;
                int px = refWin.Left + (refWin.Width / 2);
                int py = Math.Max(4, refWin.Top + (refWin.Height / 2));
                try
                {
                    IUIAutomationElement ptEl = _uia.ElementFromPoint(new TagPoint { x = px, y = py });
                    if (ptEl != null && ptEl.CurrentProcessId == pid)
                    {
                        snap.UiaAccessible = true;
                        // If ControlViewWalker returned only bridge wrapper, walk from ptEl's top ancestor within same PID
                        if (snap.Nodes.Count <= 4)
                        {
                            IUIAutomationElement cur = ptEl;
                            for (int up = 0; up < 8; up++)
                            {
                                IUIAutomationElement par = null;
                                try { par = _uia.ControlViewWalker.GetParentElement(cur); }
                                catch { break; }
                                if (par == null || SafeInt(delegate { return par.CurrentProcessId; }) != pid) break;
                                cur = par;
                            }
                            WalkUia(_uia.ControlViewWalker, cur, 0, snap.Nodes);
                        }
                    }
                }
                catch (Exception ex)
                {
                    errors.Add("ElementFromPoint:" + ex.Message);
                }
            }

            // Index key Skydive XAML controls
            for (int i = 0; i < snap.Nodes.Count; i++)
            {
                UiNodeInfo n = snap.Nodes[i];
                if (n.ControlType != 50032 /* Window */ && n.ControlType != 50033 /* Pane */)
                {
                    semanticNodesFound++;
                }

                string id = n.AutomationId ?? "";
                string nm = n.Name ?? "";

                if (id == "TaskText" || (n.ControlType == 50004 /* Edit */ && nm.IndexOf("Control computer", StringComparison.OrdinalIgnoreCase) >= 0))
                {
                    if (!snap.KeyControls.ContainsKey("TaskText")) snap.KeyControls["TaskText"] = n;
                    if (!string.IsNullOrEmpty(n.Value)) snap.DraftText = n.Value;
                }
                else if (id == "Rest" || (n.ControlType == 50000 /* Button */ && string.Equals(nm, "Control computer", StringComparison.OrdinalIgnoreCase)))
                {
                    if (!snap.KeyControls.ContainsKey("Rest")) snap.KeyControls["Rest"] = n;
                }
                else if (id == "Mic" || nm.IndexOf("Speak to Skydive", StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    if (!snap.KeyControls.ContainsKey("Mic")) snap.KeyControls["Mic"] = n;
                }
                else if (id == "Stop" || string.Equals(nm, "Stop Skydive", StringComparison.OrdinalIgnoreCase))
                {
                    if (!snap.KeyControls.ContainsKey("Stop")) snap.KeyControls["Stop"] = n;
                }
                else if (id == "Close" || nm.IndexOf("Stop and hide", StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    if (n.Left > -10000 && !snap.KeyControls.ContainsKey("Close")) snap.KeyControls["Close"] = n;
                }
                else if (id == "Orb" || id == "Expand" || nm.IndexOf("Expand voice input", StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    if (!snap.KeyControls.ContainsKey("ExpandVoice")) snap.KeyControls["ExpandVoice"] = n;
                }
                else if (id == "Reasoning" || string.Equals(nm, "Reasoning", StringComparison.OrdinalIgnoreCase))
                {
                    if (!snap.KeyControls.ContainsKey("Reasoning")) snap.KeyControls["Reasoning"] = n;
                }
                else if ((id == "Action" || (n.ControlType == 50000 && (IsSafeContinueButtonName(nm) || IsSafeRetryButtonName(nm)))) && !n.Offscreen && n.Width > 0)
                {
                    if (!snap.KeyControls.ContainsKey("Action")) snap.KeyControls["Action"] = n;
                }
                else if (id == "WorkingTitle" || id == "Title")
                {
                    if (!string.IsNullOrEmpty(nm)) snap.WorkingTitle = nm;
                    if (!snap.KeyControls.ContainsKey("WorkingTitle")) snap.KeyControls["WorkingTitle"] = n;
                }
                else if (id == "Waveform" || id == "StartingVoice")
                {
                    if (!n.Offscreen && n.Width > 0) snap.KeyControls["VoiceActive"] = n;
                }
                else if (n.ControlType == 50020 /* Text */ && !string.IsNullOrEmpty(nm) && !n.Offscreen && nm != "Control computer" && nm != "Esc" && nm != "to stop")
                {
                    if (string.IsNullOrEmpty(snap.WorkingTitle)) snap.WorkingTitle = nm;
                }
            }

            if (semanticNodesFound > 0) snap.UiaAccessible = true;
            if (errors.Count > 0) snap.UiaError = string.Join(" | ", errors.ToArray());

            // Classify high-level state
            bool hasVisibleWindow = snap.OverlayPillWindow != null || snap.MainWinUiWindow != null;
            if (!hasVisibleWindow)
            {
                snap.State = "hidden";
            }
            else if (snap.KeyControls.ContainsKey("VoiceActive") ||
                     (snap.KeyControls.ContainsKey("ExpandVoice") && !snap.KeyControls["ExpandVoice"].Offscreen && snap.KeyControls["ExpandVoice"].Width > 0))
            {
                snap.State = "voice_listening";
            }
            else if (IsConnectionErrorTitle(snap.WorkingTitle) ||
                     (snap.KeyControls.ContainsKey("Action") && !snap.KeyControls["Action"].Offscreen && snap.KeyControls["Action"].Width > 0 &&
                      IsSafeRetryButtonName(snap.KeyControls["Action"].Name)))
            {
                // Skydive keeps the Stop (square) button visible while displaying "Couldn't connect to Skydive [Retry]";
                // classify this BEFORE the Stop-visible "running" check so wait_idle exits immediately instead of hanging.
                snap.State = "connection_error";
            }
            else if (snap.KeyControls.ContainsKey("Stop") && !snap.KeyControls["Stop"].Offscreen && snap.KeyControls["Stop"].Width > 0)
            {
                // If Mic name indicates listening/mute or Waveform active, distinguish voice vs running
                if (snap.KeyControls.ContainsKey("Mic") && snap.KeyControls["Mic"].Name.IndexOf("Stop", StringComparison.OrdinalIgnoreCase) >= 0)
                    snap.State = "voice_listening";
                else
                    snap.State = "running";
            }
            else if (snap.KeyControls.ContainsKey("TaskText") && !snap.KeyControls["TaskText"].Offscreen && snap.KeyControls["TaskText"].Width > 0)
            {
                snap.State = "editing";
            }
            else if (IsUsageNoticeTitle(snap.WorkingTitle) ||
                     (snap.KeyControls.ContainsKey("Action") && !snap.KeyControls["Action"].Offscreen && snap.KeyControls["Action"].Width > 0 &&
                      IsSafeContinueButtonName(snap.KeyControls["Action"].Name)))
            {
                snap.State = "paused_usage_prompt";
            }
            else if (!string.IsNullOrEmpty(snap.WorkingTitle))
            {
                snap.State = "running";
            }
            else
            {
                snap.State = "idle";
            }

            return snap;
        }

        private static bool IsUsageNoticeTitle(string title)
        {
            if (string.IsNullOrEmpty(title)) return false;
            return title.IndexOf("Usage,", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   title.IndexOf("weekly limit", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   (title.IndexOf("Paused", StringComparison.OrdinalIgnoreCase) >= 0 &&
                    title.IndexOf("limit", StringComparison.OrdinalIgnoreCase) >= 0);
        }

        private static bool IsSafeContinueButtonName(string name)
        {
            if (string.IsNullOrEmpty(name)) return false;
            string trimmed = name.Trim();
            return string.Equals(trimmed, "Continue", StringComparison.OrdinalIgnoreCase) ||
                   string.Equals(trimmed, "Resume", StringComparison.OrdinalIgnoreCase) ||
                   string.Equals(trimmed, "继续", StringComparison.OrdinalIgnoreCase);
        }

        private static bool IsConnectionErrorTitle(string title)
        {
            if (string.IsNullOrEmpty(title)) return false;
            return title.IndexOf("Couldn't connect", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   title.IndexOf("Could not connect", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   title.IndexOf("connection lost", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   title.IndexOf("unable to connect", StringComparison.OrdinalIgnoreCase) >= 0 ||
                   title.IndexOf("无法连接", StringComparison.OrdinalIgnoreCase) >= 0;
        }

        private static bool IsSafeRetryButtonName(string name)
        {
            if (string.IsNullOrEmpty(name)) return false;
            string trimmed = name.Trim();
            return string.Equals(trimmed, "Retry", StringComparison.OrdinalIgnoreCase) ||
                   string.Equals(trimmed, "Try again", StringComparison.OrdinalIgnoreCase) ||
                   string.Equals(trimmed, "重试", StringComparison.OrdinalIgnoreCase);
        }

        public string CapturePillScreenshot(SkydiveSnapshot snap)
        {
            int x = 1040, y = 0, w = 480, h = 160;
            if (snap.OverlayPillWindow != null)
            {
                x = Math.Max(0, snap.OverlayPillWindow.Left - 40);
                y = Math.Max(0, snap.OverlayPillWindow.Top);
                w = Math.Max(360, snap.OverlayPillWindow.Width + 80);
                h = Math.Max(130, snap.OverlayPillWindow.Height + 60);
            }
            else if (snap.MainWinUiWindow != null)
            {
                int cx = snap.MainWinUiWindow.Left + snap.MainWinUiWindow.Width / 2;
                x = Math.Max(0, cx - 260);
                y = Math.Max(0, snap.MainWinUiWindow.Top);
                w = 520;
                h = Math.Min(320, Math.Max(140, snap.MainWinUiWindow.Height));
            }

            string outPath = Path.Combine(_captureDir, "skydive_latest.png");
            using (Bitmap bmp = new Bitmap(w, h, PixelFormat.Format32bppArgb))
            {
                using (Graphics g = Graphics.FromImage(bmp))
                {
                    g.CopyFromScreen(x, y, 0, 0, new Size(w, h), CopyPixelOperation.SourceCopy);
                }
                bmp.Save(outPath, ImageFormat.Png);
            }
            return outPath;
        }

        private bool TryInvokeOrClick(UiNodeInfo node, out string methodUsed)
        {
            methodUsed = "none";
            if (node == null) return false;
            try
            {
                object patObj = node.Element.GetCurrentPattern(Native.UIA_InvokePatternId);
                IUIAutomationInvokePattern inv = patObj as IUIAutomationInvokePattern;
                if (inv != null)
                {
                    inv.Invoke();
                    methodUsed = "uia_invoke";
                    return true;
                }
            }
            catch { }

            if (node.Width > 2 && node.Height > 2 && !node.Offscreen)
            {
                int cx = node.Left + node.Width / 2;
                int cy = node.Top + node.Height / 2;
                Native.ClickScreenPoint(cx, cy, true);
                methodUsed = string.Format("sendinput_click({0},{1})", cx, cy);
                return true;
            }
            return false;
        }

        public Dictionary<string, object> OpenOrFocus()
        {
            SkydiveSnapshot snap = Inspect();
            bool launched = false;
            string method = "already_open";

            if (snap.SkydivePid == 0)
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = "chatgpt-desktop.exe";
                psi.Arguments = "--open-skydive";
                psi.UseShellExecute = true;
                Process.Start(psi);
                launched = true;
                method = "launch_chatgpt_open_skydive";
                for (int i = 0; i < 20; i++)
                {
                    Thread.Sleep(400);
                    snap = Inspect();
                    if (snap.SkydivePid != 0 && (snap.OverlayPillWindow != null || snap.MainWinUiWindow != null)) break;
                }
            }

            if (snap.SkydivePid != 0 && snap.State != "editing")
            {
                string m;
                if (snap.KeyControls.ContainsKey("Rest") && TryInvokeOrClick(snap.KeyControls["Rest"], out m))
                {
                    method = "rest_" + m;
                }
                else if (snap.OverlayPillWindow != null)
                {
                    // Click the text region (left-center of the pill, safely away from right-side Mic icon)
                    int cx = snap.OverlayPillWindow.Left + (int)(snap.OverlayPillWindow.Width * 0.38);
                    int cy = Math.Max(8, snap.OverlayPillWindow.Top + (int)(snap.OverlayPillWindow.Height * 0.45));
                    Native.ClickScreenPoint(cx, cy, true);
                    method = string.Format("pill_click({0},{1})", cx, cy);
                }
                else
                {
                    Native.SendKeyChord(new ushort[] { Native.VK_CONTROL, Native.VK_SHIFT, Native.VK_SPACE });
                    method = "hotkey_ctrl_shift_space";
                }
                Thread.Sleep(250);
                snap = Inspect();
            }

            var res = BuildStatusDict(snap, false, false);
            res["launched"] = launched;
            res["openMethod"] = method;
            return res;
        }

        public Dictionary<string, object> SendTextCommand(string text, bool submit, bool reopenOnComplete, bool clearExisting)
        {
            if (text == null) text = "";
            OpenOrFocus();
            Thread.Sleep(150);
            SkydiveSnapshot snap = Inspect();
            if (snap.SkydivePid == 0)
            {
                return ErrorResult("Skydive is not running and could not be launched.");
            }

            string inputMethod = "none";
            UiNodeInfo taskText = null;
            if (snap.KeyControls.ContainsKey("TaskText"))
            {
                taskText = snap.KeyControls["TaskText"];
            }

            // Ensure editor focused
            if (taskText != null)
            {
                try { taskText.Element.SetFocus(); }
                catch { }
                if (taskText.Width > 4 && taskText.Height > 4 && !taskText.Offscreen)
                {
                    Native.ClickScreenPoint(taskText.Left + Math.Min(40, taskText.Width / 2), taskText.Top + taskText.Height / 2, true);
                }
                Thread.Sleep(100);
            }
            else if (snap.OverlayPillWindow != null)
            {
                int cx = snap.OverlayPillWindow.Left + (int)(snap.OverlayPillWindow.Width * 0.38);
                int cy = Math.Max(8, snap.OverlayPillWindow.Top + (int)(snap.OverlayPillWindow.Height * 0.45));
                Native.ClickScreenPoint(cx, cy, true);
                Thread.Sleep(220);
                snap = Inspect();
                if (snap.KeyControls.ContainsKey("TaskText")) taskText = snap.KeyControls["TaskText"];
            }

            bool valueSet = false;
            if (taskText != null && clearExisting && !text.Contains("\n"))
            {
                try
                {
                    object patObj = taskText.Element.GetCurrentPattern(Native.UIA_ValuePatternId);
                    IUIAutomationValuePattern vp = patObj as IUIAutomationValuePattern;
                    if (vp != null && vp.CurrentIsReadOnly == 0)
                    {
                        vp.SetValue(text);
                        Thread.Sleep(100);
                        string readBack = vp.CurrentValue ?? "";
                        if (string.Equals(readBack, text, StringComparison.Ordinal))
                        {
                            valueSet = true;
                            inputMethod = "uia_value_pattern";
                        }
                    }
                }
                catch { }
            }

            if (!valueSet)
            {
                // Safe clipboard backup -> paste -> restore (works for all CJK / Unicode / multiline text)
                string backupText = null;
                bool hadText = false;
                try
                {
                    if (Clipboard.ContainsText())
                    {
                        backupText = Clipboard.GetText();
                        hadText = true;
                    }
                }
                catch { }

                try
                {
                    if (clearExisting)
                    {
                        Native.SendKeyChord(new ushort[] { Native.VK_CONTROL, Native.VK_A });
                        Thread.Sleep(40);
                        Native.SendKeyChord(new ushort[] { Native.VK_BACK });
                        Thread.Sleep(40);
                    }
                    Clipboard.SetText(text);
                    Thread.Sleep(40);
                    Native.SendKeyChord(new ushort[] { Native.VK_CONTROL, Native.VK_V });
                    Thread.Sleep(120);
                    inputMethod = "clipboard_paste";
                }
                finally
                {
                    if (hadText && backupText != null)
                    {
                        try { Clipboard.SetText(backupText); }
                        catch { }
                    }
                }
            }

            string submitMethod = "none";
            if (submit)
            {
                Thread.Sleep(80);
                if (reopenOnComplete)
                {
                    Native.SendKeyChord(new ushort[] { Native.VK_CONTROL, Native.VK_RETURN });
                    submitMethod = "ctrl_enter";
                }
                else
                {
                    Native.SendKeyChord(new ushort[] { Native.VK_RETURN });
                    submitMethod = "enter";
                }
                // Wait briefly for transition
                for (int i = 0; i < 8; i++)
                {
                    Thread.Sleep(180);
                    snap = Inspect();
                    if (snap.State == "running" || string.IsNullOrEmpty(snap.DraftText)) break;
                }
            }
            else
            {
                Thread.Sleep(120);
                snap = Inspect();
            }

            var res = BuildStatusDict(snap, false, false);
            res["inputMethod"] = inputMethod;
            res["submitMethod"] = submitMethod;
            res["submitted"] = submit;
            res["textLength"] = text.Length;
            return res;
        }

        public Dictionary<string, object> VoiceControl(string action)
        {
            string act = (action ?? "toggle").Trim().ToLowerInvariant();
            SkydiveSnapshot snap = Inspect();
            if (snap.SkydivePid == 0)
            {
                OpenOrFocus();
                snap = Inspect();
            }
            if (snap.SkydivePid == 0)
            {
                return ErrorResult("Skydive is not running.");
            }

            bool isListening = snap.State == "voice_listening";
            if (act == "start" && isListening)
            {
                var r = BuildStatusDict(snap, false, false);
                r["action"] = act;
                r["changed"] = false;
                r["method"] = "already_listening";
                return r;
            }
            if (act == "stop" && !isListening)
            {
                var r = BuildStatusDict(snap, false, false);
                r["action"] = act;
                r["changed"] = false;
                r["method"] = "already_not_listening";
                return r;
            }

            string method = "none";
            bool acted = false;
            if (act == "expand")
            {
                if (snap.KeyControls.ContainsKey("ExpandVoice"))
                {
                    acted = TryInvokeOrClick(snap.KeyControls["ExpandVoice"], out method);
                }
            }
            else if (act == "stop")
            {
                // Prefer Stop Skydive button to terminate active voice session deterministically; fall back to Mic
                if (snap.KeyControls.ContainsKey("Stop") && !snap.KeyControls["Stop"].Offscreen)
                {
                    acted = TryInvokeOrClick(snap.KeyControls["Stop"], out method);
                }
                else if (snap.KeyControls.ContainsKey("Mic"))
                {
                    acted = TryInvokeOrClick(snap.KeyControls["Mic"], out method);
                }
            }
            else
            {
                if (snap.KeyControls.ContainsKey("Mic"))
                {
                    acted = TryInvokeOrClick(snap.KeyControls["Mic"], out method);
                }
                else if (snap.OverlayPillWindow != null)
                {
                    // Fallback to verified right-side microphone button region of the top pill
                    int mx = snap.OverlayPillWindow.Left + snap.OverlayPillWindow.Width - 52;
                    int my = Math.Max(8, snap.OverlayPillWindow.Top + (int)(snap.OverlayPillWindow.Height * 0.45));
                    Native.ClickScreenPoint(mx, my, true);
                    method = string.Format("pill_mic_click({0},{1})", mx, my);
                    acted = true;
                }
            }

            // Poll briefly for state transition
            for (int i = 0; i < 10; i++)
            {
                Thread.Sleep(180);
                snap = Inspect();
                bool nowListening = snap.State == "voice_listening";
                if ((act == "start" && nowListening) || (act == "stop" && !nowListening) || (act == "toggle" && nowListening != isListening))
                {
                    break;
                }
            }

            var res = BuildStatusDict(snap, false, false);
            res["action"] = act;
            res["changed"] = acted;
            res["method"] = method;
            return res;
        }

        public Dictionary<string, object> StopTask(bool hideComposer)
        {
            SkydiveSnapshot snap = Inspect();
            if (snap.SkydivePid == 0)
            {
                var r = BuildStatusDict(snap, false, false);
                r["method"] = "not_running";
                return r;
            }

            string method = "none";
            bool acted = false;
            if (hideComposer && snap.KeyControls.ContainsKey("Close") && !snap.KeyControls["Close"].Offscreen)
            {
                acted = TryInvokeOrClick(snap.KeyControls["Close"], out method);
                method = "close_" + method;
            }
            else if (snap.KeyControls.ContainsKey("Stop") && !snap.KeyControls["Stop"].Offscreen)
            {
                acted = TryInvokeOrClick(snap.KeyControls["Stop"], out method);
                method = "stop_" + method;
            }
            else
            {
                // Documented Skydive global exit: press Escape twice within 1 second
                Native.SendKeyChord(new ushort[] { Native.VK_ESCAPE });
                Thread.Sleep(140);
                Native.SendKeyChord(new ushort[] { Native.VK_ESCAPE });
                method = "double_escape";
                acted = true;
            }

            Thread.Sleep(350);
            snap = Inspect();
            var res = BuildStatusDict(snap, false, false);
            res["stopped"] = acted;
            res["method"] = method;
            return res;
        }

        public Dictionary<string, object> ContinuePrompt()
        {
            SkydiveSnapshot snap = Inspect();
            if (snap.SkydivePid == 0)
            {
                return ErrorResult("Skydive is not running.");
            }
            if (!snap.KeyControls.ContainsKey("Action"))
            {
                var noBtn = BuildStatusDict(snap, false, false);
                noBtn["continued"] = false;
                noBtn["method"] = "no_action_button";
                return noBtn;
            }

            UiNodeInfo actionBtn = snap.KeyControls["Action"];
            string actionName = actionBtn.Name ?? "";
            if (!IsSafeContinueButtonName(actionName))
            {
                var blocked = BuildStatusDict(snap, false, false);
                blocked["continued"] = false;
                blocked["actionName"] = actionName;
                blocked["method"] = "blocked_non_continue_action";
                return blocked;
            }

            string method = "none";
            bool acted = TryInvokeOrClick(actionBtn, out method);

            // Wait briefly for Skydive to transition out of paused_usage_prompt into running
            // (avoid returning on a brief transient idle frame right after clicking Continue).
            int nonPausedStableCount = 0;
            for (int i = 0; i < 12; i++)
            {
                Thread.Sleep(200);
                snap = Inspect();
                if (snap.State == "running") break;
                if (snap.State != "paused_usage_prompt")
                {
                    nonPausedStableCount++;
                    if (nonPausedStableCount >= 4) break;
                }
                else
                {
                    nonPausedStableCount = 0;
                }
            }

            var res = BuildStatusDict(snap, false, false);
            res["continued"] = acted;
            res["actionName"] = actionName;
            res["method"] = method;
            return res;
        }

        public Dictionary<string, object> RetryPrompt()
        {
            SkydiveSnapshot snap = Inspect();
            if (snap.SkydivePid == 0)
            {
                return ErrorResult("Skydive is not running.");
            }
            if (!snap.KeyControls.ContainsKey("Action"))
            {
                var noBtn = BuildStatusDict(snap, false, false);
                noBtn["retried"] = false;
                noBtn["method"] = "no_action_button";
                return noBtn;
            }

            UiNodeInfo actionBtn = snap.KeyControls["Action"];
            string actionName = actionBtn.Name ?? "";
            if (!IsSafeRetryButtonName(actionName))
            {
                var blocked = BuildStatusDict(snap, false, false);
                blocked["retried"] = false;
                blocked["actionName"] = actionName;
                blocked["method"] = "blocked_non_retry_action";
                return blocked;
            }

            string method = "none";
            bool acted = TryInvokeOrClick(actionBtn, out method);

            for (int i = 0; i < 12; i++)
            {
                Thread.Sleep(220);
                snap = Inspect();
                if (snap.State != "connection_error") break;
            }

            var res = BuildStatusDict(snap, false, false);
            res["retried"] = acted;
            res["actionName"] = actionName;
            res["method"] = method;
            return res;
        }

        public Dictionary<string, object> WaitUntilIdle(int timeoutMs, int pollMs)
        {
            if (timeoutMs < 500) timeoutMs = 500;
            if (pollMs < 150) pollMs = 150;
            Stopwatch sw = Stopwatch.StartNew();
            List<Dictionary<string, object>> timeline = new List<Dictionary<string, object>>();
            string lastKey = "";
            SkydiveSnapshot snap = Inspect();

            while (sw.ElapsedMilliseconds < timeoutMs)
            {
                snap = Inspect();
                string key = snap.State + "|" + (snap.WorkingTitle ?? "");
                if (key != lastKey)
                {
                    var ev = new Dictionary<string, object>();
                    ev["elapsedMs"] = sw.ElapsedMilliseconds;
                    ev["state"] = snap.State;
                    ev["workingTitle"] = snap.WorkingTitle ?? "";
                    timeline.Add(ev);
                    lastKey = key;
                }

                if (snap.State != "running" && snap.State != "voice_listening")
                {
                    break;
                }
                Thread.Sleep(pollMs);
            }

            var res = BuildStatusDict(snap, false, false);
            res["timedOut"] = (snap.State == "running" || snap.State == "voice_listening");
            res["elapsedMs"] = sw.ElapsedMilliseconds;
            res["timeline"] = timeline;
            return res;
        }

        public Dictionary<string, object> BuildStatusDict(SkydiveSnapshot snap, bool includeTree, bool captureScreenshot)
        {
            var d = new Dictionary<string, object>();
            d["ok"] = true;
            d["bridge"] = Native.InspectToken((uint)Process.GetCurrentProcess().Id);
            d["skydivePid"] = snap.SkydivePid;
            d["skydiveImagePath"] = snap.SkydiveImagePath ?? "";
            if (snap.SkydiveToken != null) d["skydiveToken"] = snap.SkydiveToken;
            d["state"] = snap.State ?? "unknown";
            d["uiaAccessible"] = snap.UiaAccessible;
            if (!string.IsNullOrEmpty(snap.UiaError)) d["uiaError"] = snap.UiaError;
            d["workingTitle"] = snap.WorkingTitle ?? "";
            d["draftText"] = snap.DraftText ?? "";
            d["nodeCount"] = snap.Nodes.Count;

            if (snap.OverlayPillWindow != null)
            {
                var pr = new Dictionary<string, object>();
                pr["hwnd"] = string.Format("0x{0:X}", snap.OverlayPillWindow.Hwnd.ToInt64());
                pr["left"] = snap.OverlayPillWindow.Left;
                pr["top"] = snap.OverlayPillWindow.Top;
                pr["width"] = snap.OverlayPillWindow.Width;
                pr["height"] = snap.OverlayPillWindow.Height;
                d["pillRect"] = pr;
            }

            var kc = new Dictionary<string, object>();
            foreach (var kv in snap.KeyControls)
            {
                kc[kv.Key] = kv.Value.ToDict();
            }
            d["controls"] = kc;

            if (includeTree)
            {
                var nodes = new List<object>();
                for (int i = 0; i < snap.Nodes.Count; i++) nodes.Add(snap.Nodes[i].ToDict());
                d["uiaTree"] = nodes;
            }

            if (captureScreenshot)
            {
                try { d["screenshotPath"] = CapturePillScreenshot(snap); }
                catch (Exception ex) { d["screenshotError"] = ex.Message; }
            }
            return d;
        }

        public static Dictionary<string, object> ErrorResult(string message)
        {
            var d = new Dictionary<string, object>();
            d["ok"] = false;
            d["error"] = message;
            return d;
        }
    }

    internal sealed class WorkItem
    {
        public Dictionary<string, object> Request;
        public Dictionary<string, object> Response;
        public ManualResetEventSlim Done = new ManualResetEventSlim(false);
    }

    internal static class Program
    {
        private static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 8 * 1024 * 1024 };
        private static readonly BlockingCollection<WorkItem> StaQueue = new BlockingCollection<WorkItem>();
        private static volatile bool _running = true;

        private static string GetUserSid()
        {
            return WindowsIdentity.GetCurrent().User.Value;
        }

        private static string GetPipeName()
        {
            return "airi-skydive-bridge-" + GetUserSid();
        }

        private static string GetStateDir()
        {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "AIRI", "skydive-bridge");
        }

        private static string GenerateToken()
        {
            byte[] bytes = new byte[32];
            using (var rng = RandomNumberGenerator.Create()) rng.GetBytes(bytes);
            StringBuilder sb = new StringBuilder(64);
            for (int i = 0; i < bytes.Length; i++) sb.Append(bytes[i].ToString("x2"));
            return sb.ToString();
        }

        private static void WriteSessionFile(string stateDir, string pipeName, string token, Dictionary<string, object> bridgeToken)
        {
            Directory.CreateDirectory(stateDir);
            string sessionPath = Path.Combine(stateDir, "session.json");
            var info = new Dictionary<string, object>();
            info["pid"] = Process.GetCurrentProcess().Id;
            info["pipeName"] = pipeName;
            info["pipePath"] = @"\\.\pipe\" + pipeName;
            info["token"] = token;
            info["startedAtUtc"] = DateTime.UtcNow.ToString("o");
            info["bridgeToken"] = bridgeToken;
            File.WriteAllText(sessionPath, Json.Serialize(info), new UTF8Encoding(false));

            // Harden file ACL to current user + Administrators + SYSTEM only
            try
            {
                FileSecurity fs = new FileSecurity();
                fs.SetAccessRuleProtection(true, false);
                fs.AddAccessRule(new FileSystemAccessRule(WindowsIdentity.GetCurrent().User, FileSystemRights.FullControl, AccessControlType.Allow));
                fs.AddAccessRule(new FileSystemAccessRule(new SecurityIdentifier(WellKnownSidType.BuiltinAdministratorsSid, null), FileSystemRights.FullControl, AccessControlType.Allow));
                fs.AddAccessRule(new FileSystemAccessRule(new SecurityIdentifier(WellKnownSidType.LocalSystemSid, null), FileSystemRights.FullControl, AccessControlType.Allow));
                File.SetAccessControl(sessionPath, fs);
            }
            catch { }
        }

        private static NamedPipeServerStream CreateHardenedPipeServer(string pipeName)
        {
            // Current-user-only DACL + Medium Mandatory Label SACL so same-user Medium CLI/MCP can connect to High/UIAccess Bridge.
            string userSid = GetUserSid();
            string sddl = string.Format("D:(A;;GRGW;;;{0})(A;;GA;;;BA)(A;;GA;;;SY)S:(ML;;NW;;;ME)", userSid);

            IntPtr pSd;
            uint sdSize;
            if (!Native.ConvertStringSecurityDescriptorToSecurityDescriptor(sddl, 1 /* SDDL_REVISION_1 */, out pSd, out sdSize))
            {
                throw new InvalidOperationException("ConvertStringSecurityDescriptorToSecurityDescriptor failed: " + Marshal.GetLastWin32Error());
            }

            try
            {
                Native.SECURITY_ATTRIBUTES sa = new Native.SECURITY_ATTRIBUTES();
                sa.nLength = Marshal.SizeOf(typeof(Native.SECURITY_ATTRIBUTES));
                sa.lpSecurityDescriptor = pSd;
                sa.bInheritHandle = false;

                Microsoft.Win32.SafeHandles.SafePipeHandle handle = Native.CreateNamedPipe(
                    @"\\.\pipe\" + pipeName,
                    Native.PIPE_ACCESS_DUPLEX,
                    Native.PIPE_TYPE_BYTE | Native.PIPE_READMODE_BYTE | Native.PIPE_WAIT,
                    Native.PIPE_UNLIMITED_INSTANCES,
                    65536,
                    65536,
                    0,
                    ref sa);

                if (handle.IsInvalid)
                {
                    throw new InvalidOperationException("CreateNamedPipe failed: " + Marshal.GetLastWin32Error());
                }
                return new NamedPipeServerStream(PipeDirection.InOut, false, false, handle);
            }
            finally
            {
                Native.LocalFree(pSd);
            }
        }

        private static Dictionary<string, object> DispatchOnSta(SkydiveController ctrl, Dictionary<string, object> req)
        {
            string cmd = req.ContainsKey("command") ? Convert.ToString(req["command"]) : "";
            switch (cmd)
            {
                case "ping":
                {
                    SkydiveSnapshot snap = ctrl.Inspect();
                    return ctrl.BuildStatusDict(snap, false, false);
                }
                case "status":
                {
                    bool includeTree = req.ContainsKey("includeTree") && Convert.ToBoolean(req["includeTree"]);
                    bool capture = req.ContainsKey("captureScreenshot") && Convert.ToBoolean(req["captureScreenshot"]);
                    SkydiveSnapshot snap = ctrl.Inspect();
                    return ctrl.BuildStatusDict(snap, includeTree, capture);
                }
                case "open":
                    return ctrl.OpenOrFocus();
                case "send_text":
                {
                    string text = req.ContainsKey("text") ? Convert.ToString(req["text"]) : "";
                    bool submit = !req.ContainsKey("submit") || Convert.ToBoolean(req["submit"]);
                    bool reopen = req.ContainsKey("reopenOnComplete") && Convert.ToBoolean(req["reopenOnComplete"]);
                    bool clear = !req.ContainsKey("clearExisting") || Convert.ToBoolean(req["clearExisting"]);
                    return ctrl.SendTextCommand(text, submit, reopen, clear);
                }
                case "voice_control":
                {
                    string action = req.ContainsKey("action") ? Convert.ToString(req["action"]) : "toggle";
                    return ctrl.VoiceControl(action);
                }
                case "stop":
                {
                    bool hide = req.ContainsKey("hide") && Convert.ToBoolean(req["hide"]);
                    return ctrl.StopTask(hide);
                }
                case "continue_prompt":
                    return ctrl.ContinuePrompt();
                case "retry_prompt":
                    return ctrl.RetryPrompt();
                case "wait_idle":
                {
                    int timeoutMs = req.ContainsKey("timeoutMs") ? Convert.ToInt32(req["timeoutMs"]) : 120000;
                    int pollMs = req.ContainsKey("pollMs") ? Convert.ToInt32(req["pollMs"]) : 500;
                    return ctrl.WaitUntilIdle(timeoutMs, pollMs);
                }
                case "shutdown":
                {
                    _running = false;
                    var d = new Dictionary<string, object>();
                    d["ok"] = true;
                    d["shuttingDown"] = true;
                    return d;
                }
                default:
                    return SkydiveController.ErrorResult("Unsupported command: " + cmd);
            }
        }

        [STAThread]
        public static int Main(string[] args)
        {
            try { Native.SetProcessDPIAware(); }
            catch { }

            string stateDir = GetStateDir();
            string captureDir = Path.Combine(stateDir, "captures");
            SkydiveController ctrl = new SkydiveController(captureDir);

            bool probeOnce = false;
            bool includeTree = false;
            for (int i = 0; i < args.Length; i++)
            {
                if (args[i] == "--probe-once") probeOnce = true;
                if (args[i] == "--include-tree") includeTree = true;
            }

            if (probeOnce)
            {
                SkydiveSnapshot snap = ctrl.Inspect();
                var res = ctrl.BuildStatusDict(snap, includeTree, false);
                Console.OutputEncoding = Encoding.UTF8;
                Console.WriteLine(Json.Serialize(res));
                return 0;
            }

            string pipeName = GetPipeName();
            string authToken = GenerateToken();
            var myToken = Native.InspectToken((uint)Process.GetCurrentProcess().Id);
            WriteSessionFile(stateDir, pipeName, authToken, myToken);

            // Background pipe accept loop; all UIA/Clipboard work executes serialized on this main STA thread
            Thread pipeThread = new Thread(delegate()
            {
                while (_running)
                {
                    NamedPipeServerStream server = null;
                    try
                    {
                        server = CreateHardenedPipeServer(pipeName);
                        server.WaitForConnection();
                        using (StreamReader reader = new StreamReader(server, Encoding.UTF8, false, 4096, true))
                        using (StreamWriter writer = new StreamWriter(server, new UTF8Encoding(false), 4096, true))
                        {
                            string line = reader.ReadLine();
                            if (!string.IsNullOrEmpty(line))
                            {
                                Dictionary<string, object> resp;
                                try
                                {
                                    var req = Json.Deserialize<Dictionary<string, object>>(line);
                                    string reqTok = (req != null && req.ContainsKey("token")) ? Convert.ToString(req["token"]) : "";
                                    if (!string.Equals(reqTok, authToken, StringComparison.Ordinal))
                                    {
                                        resp = SkydiveController.ErrorResult("Unauthorized: invalid session token.");
                                    }
                                    else
                                    {
                                        WorkItem wi = new WorkItem { Request = req };
                                        StaQueue.Add(wi);
                                        wi.Done.Wait();
                                        resp = wi.Response;
                                    }
                                }
                                catch (Exception ex)
                                {
                                    resp = SkydiveController.ErrorResult("Bridge request error: " + ex.Message);
                                }
                                writer.WriteLine(Json.Serialize(resp));
                                writer.Flush();
                            }
                        }
                    }
                    catch
                    {
                        if (_running) Thread.Sleep(150);
                    }
                    finally
                    {
                        if (server != null)
                        {
                            try { server.Dispose(); }
                            catch { }
                        }
                    }
                }
                StaQueue.CompleteAdding();
            });
            pipeThread.IsBackground = true;
            pipeThread.Start();

            try
            {
                foreach (WorkItem wi in StaQueue.GetConsumingEnumerable())
                {
                    try { wi.Response = DispatchOnSta(ctrl, wi.Request); }
                    catch (Exception ex) { wi.Response = SkydiveController.ErrorResult("STA execution error: " + ex.Message); }
                    finally { wi.Done.Set(); }
                    if (!_running) break;
                }
            }
            finally
            {
                try
                {
                    string sessionPath = Path.Combine(stateDir, "session.json");
                    if (File.Exists(sessionPath)) File.Delete(sessionPath);
                }
                catch { }
            }

            return 0;
        }
    }
}
