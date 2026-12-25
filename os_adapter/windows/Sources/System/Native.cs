// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;

namespace ComputerUse.Windows
{
    internal static class Native
    {
        [StructLayout(LayoutKind.Sequential)]
        internal struct RECT
        {
            internal int Left, Top, Right, Bottom;
            internal Rectangle Box
            {
                get {
                    return Rectangle.FromLTRB(Left, Top, Right, Bottom);
                }
            }
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct POINT
        {
            internal int X, Y;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct GUI
        {
            internal int Size;
            internal uint Flags;
            internal IntPtr Active, Focus, Capture, MenuOwner, MoveSize, Caret;
            internal RECT CaretRect;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct INPUT
        {
            internal uint Type;
            internal UNION Data;
        }

        [StructLayout(LayoutKind.Explicit)]
        internal struct UNION
        {
            [FieldOffset(0)]
            internal MOUSE Mouse;
            [FieldOffset(0)]
            internal KEY Keyboard;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct MOUSE
        {
            internal int X, Y;
            internal uint Data, Flags, Time;
            internal UIntPtr Extra;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct KEY
        {
            internal ushort Code, Scan;
            internal uint Flags, Time;
            internal UIntPtr Extra;
        }

        internal delegate bool EnumProc(IntPtr hwnd, IntPtr arg);
        internal delegate void EventProc(IntPtr hook, uint kind, IntPtr hwnd, int objectId, int childId, uint thread,
                                         uint time);
        [DllImport("user32.dll")]
        internal static extern bool EnumWindows(EnumProc proc, IntPtr arg);
        [DllImport("user32.dll")]
        internal static extern bool IsWindow(IntPtr h);
        [DllImport("user32.dll")]
        internal static extern bool IsWindowVisible(IntPtr h);
        [DllImport("user32.dll")]
        internal static extern bool IsWindowEnabled(IntPtr h);
        [DllImport("user32.dll")]
        internal static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")]
        internal static extern bool IsChild(IntPtr parent, IntPtr child);
        [DllImport("user32.dll")]
        internal static extern IntPtr GetAncestor(IntPtr h, uint flags);
        [DllImport("user32.dll")]
        internal static extern IntPtr GetWindow(IntPtr h, uint command);
        [DllImport("user32.dll")]
        internal static extern IntPtr MonitorFromWindow(IntPtr h, uint flags);
        [DllImport("user32.dll", EntryPoint = "GetWindowLongPtrW")]
        internal static extern IntPtr GetWindowLongPtr(IntPtr h, int index);
        [DllImport("user32.dll")]
        internal static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")]
        internal static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
        [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        internal static extern int GetWindowText(IntPtr h, StringBuilder text, int length);
        [DllImport("kernel32.dll")]
        internal static extern void SetLastError(uint error);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        internal static extern int GetClassName(IntPtr h, StringBuilder text, int length);
        [DllImport("user32.dll")]
        internal static extern bool GetWindowRect(IntPtr h, out RECT r);
        [DllImport("user32.dll")]
        internal static extern bool GetClientRect(IntPtr h, out RECT r);
        [DllImport("user32.dll")]
        internal static extern bool ClientToScreen(IntPtr h, ref POINT p);
        [DllImport("user32.dll")]
        internal static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
        [DllImport("user32.dll")]
        internal static extern bool SetForegroundWindow(IntPtr h);
        [DllImport("user32.dll")]
        internal static extern bool ShowWindow(IntPtr h, int command);
        [DllImport("user32.dll")]
        internal static extern bool ShowWindowAsync(IntPtr h, int command);
        [DllImport("user32.dll")]
        internal static extern bool GetGUIThreadInfo(uint thread, ref GUI info);
        [DllImport("kernel32.dll")]
        internal static extern uint GetCurrentThreadId();
        [DllImport("user32.dll")]
        internal static extern IntPtr WindowFromPoint(POINT point);
        [DllImport("user32.dll")]
        internal static extern bool GetCursorPos(out POINT point);
        [DllImport("user32.dll")]
        internal static extern short GetAsyncKeyState(int key);
        [DllImport("user32.dll", EntryPoint = "SendInput", SetLastError = true)]
        static extern uint SendInputRaw(uint count, INPUT[] inputs, int size);
        static long lastVisualInput;
        static long lastVisualInputUtcNs;
        internal const int VisualInputGraceMs = 100;
        // Count only events actually accepted by the OS from this driver. A
        // concurrent typist's keys are never inspected or attributed to us.
        internal static long GlobalEvents;
        internal static long LastVisualInputUtcNs
        {
            get { return Interlocked.Read(ref lastVisualInputUtcNs); }
        }
        internal static void NoteVisualInput()
        {
            Interlocked.Exchange(ref lastVisualInput, (long)Math.Ceiling(Wire.Now));
            long utcNs = (DateTime.UtcNow - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).Ticks * 100;
            Interlocked.Exchange(ref lastVisualInputUtcNs, utcNs);
        }

        internal static uint SendInput(uint count, INPUT[] inputs, int size, bool globalInputAllowed)
        {
            NativeGlobalInput.Require(globalInputAllowed);
            SetLastError(0);
            uint sent = SendInputRaw(count, inputs, size);
            if (sent != count)
            {
                int error = Marshal.GetLastWin32Error();
                if (error != 0) NativeSystemInput.LastError = error;
            }
            if (sent > 0)
            {
                Interlocked.Add(ref GlobalEvents, sent);
                NoteVisualInput();
            }
            return sent;
        }

        [DllImport("dwmapi.dll")]
        static extern int DwmFlush();
        internal static bool RecentVisualInput()
        {
            long changed = Interlocked.Read(ref lastVisualInput);
            return changed != 0 && Wire.Now - changed < VisualInputGraceMs;
        }

        internal static void SettleRecentInput(Request r)
        {
            long changed = Interlocked.Read(ref lastVisualInput);
            if (changed == 0 || Wire.Now - changed >= VisualInputGraceMs)
                return;
            // SendInput returns before the application consumes its queue and
            // paints. Give that recent request a small, bounded rendering grace
            // before pixels, without replaying input or claiming task readiness.
            while (Wire.Now - changed < VisualInputGraceMs)
                r.Wait(Math.Max(1, Math.Min(10, (int)Math.Ceiling(VisualInputGraceMs - (Wire.Now - changed)))));
            r.Check();
            DwmFlush();
            r.Check();
        }

        [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        internal static extern IntPtr SendMessageTimeout(IntPtr h, uint message, IntPtr w, string text, uint flags,
                                                         uint timeout, out UIntPtr result);
        [DllImport("user32.dll", EntryPoint = "SendMessageTimeoutW", SetLastError = true)]
        internal static extern IntPtr SendMessageTimeoutRaw(IntPtr h, uint message, IntPtr w, IntPtr l, uint flags,
                                                            uint timeout, out UIntPtr result);
        [DllImport("user32.dll")]
        internal static extern uint GetClipboardSequenceNumber();
        [DllImport("user32.dll")]
        internal static extern IntPtr OpenInputDesktop(uint flags, bool inherit, uint access);
        [DllImport("user32.dll")]
        internal static extern bool CloseDesktop(IntPtr desktop);
        [DllImport("user32.dll")]
        internal static extern IntPtr GetThreadDesktop(uint thread);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        internal static extern bool GetUserObjectInformation(IntPtr handle, int index, StringBuilder value, int length,
                                                             out uint required);
        [DllImport("user32.dll")]
        internal static extern bool SetProcessDPIAware();
        [DllImport("user32.dll")]
        internal static extern bool SetProcessDpiAwarenessContext(IntPtr context);
        [DllImport("user32.dll")]
        internal static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
        [DllImport("user32.dll")]
        internal static extern IntPtr GetWindowDpiAwarenessContext(IntPtr h);
        [DllImport("user32.dll")]
        static extern uint GetDpiForWindow(IntPtr h);
        internal static int WindowDpi(IntPtr handle)
        {
            try { return (int)GetDpiForWindow(handle); }
            catch (EntryPointNotFoundException) { return 0; }
        }
        [DllImport("dwmapi.dll")]
        internal static extern int DwmGetWindowAttribute(IntPtr h, uint attr, out int value, int size);
        [DllImport("user32.dll")]
        internal static extern IntPtr SetWinEventHook(uint min, uint max, IntPtr module, EventProc callback,
                                                      uint process, uint thread, uint flags);
        [DllImport("user32.dll")]
        internal static extern bool UnhookWinEvent(IntPtr hook);
        static readonly Dictionary<IntPtr, long> generations = new Dictionary<IntPtr, long>();
        internal static volatile bool GenerationTrackingAvailable;
        static EventProc destroy;
        static volatile NativeWindowEvents windowEvents;
        internal static void RequireWindowEvents(uint pid, long started)
        {
            if (GenerationTrackingAvailable) return;
            var current = windowEvents;
            if (current == null || !current.Observe(pid, started))
                throw new Failure("observation_incomplete",
                    "Cannot retain this window identity. Desktop destroy and create events and the original " +
                    "process's window event subscription are unavailable. A matching HWND alone is inconclusive.");
        }
        internal static void InitializeDpiAwareness()
        {
            try
            {
                SetProcessDpiAwarenessContext(new IntPtr(-4));
            }
            catch (EntryPointNotFoundException)
            {
                SetProcessDPIAware();
            }
        }

        internal static void Initialize(bool trackWindowKeyboard = true, bool trackCapture = false)
        {
            InitializeDpiAwareness();
            var ready = new ManualResetEvent(false);
            var thread = new Thread(() =>
                                    {
                                        destroy = (hook, kind, h, obj, child, tid, time) =>
                                        {
                                            if (obj == 0 && child == 0)
                                                lock (generations)
                                                {
                                                    long n;
                                                    generations.TryGetValue(h, out n);
                                                    generations[h] = n + 1;
                                                }
                                        };
                                        var subscription =
                                            SetWinEventHook(0x8001, 0x8001, IntPtr.Zero, destroy, 0, 0, 0);
                                        // Reuse also requires a new CREATE. IsWindow still detects a
                                        // closed address even in the absence of DESTROY notifications.
                                        if (subscription == IntPtr.Zero)
                                            subscription = SetWinEventHook(0x8000, 0x8000, IntPtr.Zero, destroy, 0, 0, 0);
                                        if (subscription == IntPtr.Zero)
                                            windowEvents = new NativeWindowEvents(destroy);
                                        GenerationTrackingAvailable = subscription != IntPtr.Zero;
                                        using (trackWindowKeyboard ? NativeWindowKeyboardFocus.Observe() : null)
                                        using (NativeDesktopEvents.Observe(!trackWindowKeyboard, trackCapture))
                                        using (var availability = NativeDesktopState.Observe())
                                        {
                                            ready.Set();
                                            try
                                            {
                                                Application.Run();
                                            }
                                            finally
                                            {
                                                GenerationTrackingAvailable = false;
                                                var scoped = windowEvents;
                                                windowEvents = null;
                                                if (scoped != null) scoped.Dispose();
                                                if (subscription != IntPtr.Zero)
                                                    UnhookWinEvent(subscription);
                                            }
                                        }
                                    });
            thread.IsBackground = true;
            thread.SetApartmentState(ApartmentState.STA);
            thread.Start();
            ready.WaitOne();
        }

        internal static long Generation(IntPtr h)
        {
            lock (generations)
            {
                long n;
                generations.TryGetValue(h, out n);
                return n;
            }
        }

        internal static Dictionary<IntPtr, long> GenerationSnapshot()
        {
            lock (generations) return new Dictionary<IntPtr, long>(generations);
        }

        internal static bool Interactive(bool requireForeground = true)
        {
            string reason;
            return Interactive(out reason, requireForeground);
        }

        internal static bool Interactive(out string reason, bool requireForeground = true)
        {
            var input = OpenInputDesktop(0, false, 1);
            if (input == IntPtr.Zero)
            {
                reason = "inputDesktopUnavailable";
                return false;
            }
            bool verifyCleanup = false;
            Exception primary = null;
            try
            {
                var a = new StringBuilder(256);
                var b = new StringBuilder(256);
                uint size;
                if (!GetUserObjectInformation(input, 2, a, 512, out size) ||
                    !GetUserObjectInformation(GetThreadDesktop(GetCurrentThreadId()), 2, b, 512, out size))
                {
                    reason = "desktopIdentityUnavailable";
                    return false;
                }
                if (a.ToString() != b.ToString())
                {
                    reason = "differentInputDesktop";
                    return false;
                }
                // Preserve the original nonzero-foreground and explicit false
                // paths, including their query sequence. Only FG0 needs the
                // stronger own-session and same-desktop-object evidence.
                if (!requireForeground || GetForegroundWindow() != IntPtr.Zero)
                {
                    reason = "interactive";
                    return true;
                }
                verifyCleanup = true;
                bool ready = NativeNullForegroundDesktop.Query(input, new NativeNullForegroundDesktopWin32());
                reason = ready ? "interactive" : "desktopNotConfirmed";
                return ready;
            }
            catch (Exception error)
            {
                primary = error;
                throw;
            }
            finally
            {
                if (!verifyCleanup)
                    CloseDesktop(input);
                else
                {
                    bool closed = false;
                    Exception cleanup = null;
                    try
                    {
                        closed = CloseDesktop(input);
                    }
                    catch (Exception error)
                    {
                        cleanup = error;
                    }
                    if (!closed)
                        throw new NativeDesktopCleanupFailure(
                            "CloseDesktop did not confirm release" +
                                (cleanup == null ? "." : ": " + cleanup.GetType().Name + ": " + cleanup.Message),
                            primary);
                }
            }
        }

        internal static string Title(IntPtr h)
        {
            var b = new StringBuilder(4096);
            GetWindowText(h, b, b.Capacity);
            return b.ToString();
        }

        internal static bool TryCaption(IntPtr h, out string caption)
        {
            var buffer = new StringBuilder(4096);
            SetLastError(0);
            int length = GetWindowText(h, buffer, buffer.Capacity);
            int error = Marshal.GetLastWin32Error();
            caption = buffer.ToString();
            return length != 0 || error == 0;
        }

        internal static string Class(IntPtr h)
        {
            var b = new StringBuilder(256);
            GetClassName(h, b, b.Capacity);
            return b.ToString();
        }

        const string RendererHost = "Chrome_RenderWidgetHostHWND", DocumentFrame = "Chrome_WidgetWin_1";

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string name, string title);
        internal static bool DetachedDocumentFrame(IntPtr handle)
        {
            return GetForegroundWindow() != handle && Class(handle) == DocumentFrame && !IsIconic(handle) &&
                   FindWindowEx(handle, IntPtr.Zero, RendererHost, null) == IntPtr.Zero;
        }

        // These HWNDs can be inactive proxies for a separate document.
        // The outer frame can acknowledge a character without forwarding
        // it and can activate on a raw DOWN after a foreground click.
        internal static bool BackgroundDocumentSource(IntPtr handle)
        {
            if (GetAncestor(handle, 2) == GetForegroundWindow()) return false;
            var name = Class(handle);
            return name == RendererHost || name == DocumentFrame;
        }

        internal static bool WpfSource(IntPtr handle)
        {
            return Class(handle).StartsWith("HwndWrapper[", StringComparison.Ordinal);
        }

        internal static Rectangle Bounds(IntPtr h)
        {
            RECT r;
            if (!GetWindowRect(h, out r) || r.Right <= r.Left || r.Bottom <= r.Top)
                throw new Failure("stale_target", "window geometry unavailable");
            return r.Box;
        }

        internal static uint PID(IntPtr h)
        {
            uint id;
            GetWindowThreadProcessId(h, out id);
            return id;
        }

        internal static bool Inside(IntPtr window, IntPtr child)
        {
            return child == window || (child != IntPtr.Zero && IsChild(window, child));
        }

        internal static bool NoActivate(IntPtr window)
        {
            return (GetWindowLongPtr(window, -20).ToInt64() & 0x08000000L) != 0;
        }

        internal static bool PointerForeground(IntPtr window, IntPtr foreground)
        {
            if (window == foreground)
                return true;
            if (!NoActivate(window))
                return false;
            // Nonactivating popups keep their owner's foreground. This is
            // pointer readiness only, not keyboard focus or a new App scope.
            var seen = new HashSet<IntPtr>();
            var owner = GetWindow(window, 4);
            for (int n = 0; n < 64 && owner != IntPtr.Zero && seen.Add(owner); n++, owner = GetWindow(owner, 4))
                if (owner == foreground)
                    return IsWindowVisible(owner) && !IsIconic(owner);
            return false;
        }

        internal static IntPtr Focus(IntPtr h)
        {
            uint pid;
            var info = new GUI { Size = Marshal.SizeOf(typeof(GUI)) };
            return GetGUIThreadInfo(GetWindowThreadProcessId(h, out pid), ref info) ? info.Focus : IntPtr.Zero;
        }

        internal static List<IntPtr> Windows()
        {
            var result = new List<IntPtr>();
            EnumWindows(
                (h, p) =>
                {
                    int cloaked;
                    if (IsWindowVisible(h) && !DesktopDecorationWindow.IsDecoration(h) &&
                        (DwmGetWindowAttribute(h, 14, out cloaked, 4) != 0 || cloaked == 0))
                        result.Add(h);
                    return true;
                },
                IntPtr.Zero);
            return result;
        }

        internal static void Released()
        {
            foreach (int key in new[] { 1, 2, 4, 16, 17, 18, 91, 92 }

            )
                if ((GetAsyncKeyState(key) & 0x8000) != 0)
                    throw new Failure("input_unavailable", "a user key or mouse button is held; no input sent",
                                      "release held input before continuing");
        }

        internal static void Foreground(Window window, bool allowed, Request r, bool allowRecovery = false,
                                        Action validate = null)
        {
            window.Validate();
            var h = window.Handle;
            if (!Interactive())
                throw Failure.DesktopUnavailable("input requires the unlocked interactive desktop");
            if (GetForegroundWindow() == h && !IsIconic(h))
                return;
            if (NoActivate(h))
                throw new Failure(
                    "input_unavailable",
                    "the selected window is nonactivating; foreground preparation would change its popup lifecycle; no requested input sent",
                    "read the popup's current image and use its reachable pointer controls while its confirmed owner is foreground");
            if (!allowed)
                throw new Failure(
                    "input_unavailable",
                    "this route needs the target foreground window; foreground preparation was not selected",
                    "use a supported background control action or select foreground preparation");
            NativeDesktopState.RequireInput();
            Released();
            r.Check();
            r.Effect = true;
            if (IsIconic(h))
            {
                // Async restoration cannot hang this worker behind a blocked
                // target message loop. Check the actual state within a budget.
                ShowWindowAsync(h, 9);
                for (int i = 0; i < 50 && IsIconic(h); i++)
                {
                    r.Wait(20);
                    window.Validate();
                }

                if (IsIconic(h))
                    throw new Failure("observation_unavailable",
                                      "the selected window did not restore within the preparation budget",
                                      "restore the intended window and read it again");
            }

            window.Validate();
            r.Check();
            bool granted = SetForegroundWindow(h);
            for (int i = 0; i < 15 && GetForegroundWindow() != h; i++)
            {
                r.Wait(20);
                window.Validate();
            }

            string focusFailure = null;
            double focusMs = 0;
            if (GetForegroundWindow() != h)
            {
                // Some modern providers own the activation path. This prepares
                // focus only; the requested input has not been dispatched.
                // Do not attach unrelated input queues or synthesize Alt keys.
                r.Check();
                window.Validate();
                double focusStarted = Wire.Now;
                try
                {
                    var currentForeground = GetForegroundWindow();
                    bool recoveringHidden =
                        allowRecovery && currentForeground != IntPtr.Zero && !IsWindowVisible(currentForeground);
                    if (!recoveringHidden)
                        UiaElement.FromHandle(h).SetFocus();
                    else
                    {
                        int remaining = (int)Math.Min(250, Math.Min(r.Deadline, r.ObservationDeadline) - Wire.Now);
                        if (remaining >= UiaClient.MinimumTransactionMs)
                            using (UiaClient.TransactionBudget(remaining))
                            {
                                UiaElement.FromHandle(h).SetFocus();
                            }
                        else
                            focusFailure = "foreground focus budget unavailable";
                    }
                }
                catch (InvalidOperationException error)
                {
                    focusFailure = error.GetType().Name + ": " + error.Message;
                }
                catch (COMException error)
                {
                    focusFailure = error.ErrorCode.ToString("X8") + ": " + error.Message;
                }
                catch (TimeoutException error)
                {
                    focusFailure = error.GetType().Name + ": " + error.Message;
                }

                focusMs = Wire.Now - focusStarted;
                for (int i = 0; i < 15 && GetForegroundWindow() != h; i++)
                {
                    r.Wait(20);
                    window.Validate();
                }
            }

            window.Validate();
            if (GetForegroundWindow() != h && allowRecovery && !r.Dispatched)
            {
                try
                {
                    Console.Error.WriteLine(Wire.Json(
                        Wire.Obj("kind", "foreground_recovery_preparation", "target", h.ToInt64(), "focusAttemptMs",
                                 focusMs, "focusFailure", focusFailure, "observationRemainingMs",
                                 Math.Min(r.Deadline, r.ObservationDeadline) - Wire.Now)));
                }
                catch (System.IO.IOException)
                {
                }

                NativeForegroundRecovery.Restore(window, r, validate);
            }

            if (GetForegroundWindow() != h)
            {
                var foreground = GetForegroundWindow();
                var queue = new GUI { Size = Marshal.SizeOf(typeof(GUI)) };
                bool known = GetGUIThreadInfo(0, ref queue);
                try
                {
                    Console.Error.WriteLine(Wire.Json(Wire.Obj(
                        "kind", "foreground_preparation_denied", "target", h.ToInt64(), "targetPid", window.Pid,
                        "activationAccepted", granted, "focusFailure", focusFailure, "foreground", foreground.ToInt64(),
                        "foregroundPid", PID(foreground), "foregroundClass", Class(foreground), "foregroundVisible",
                        IsWindowVisible(foreground), "queueKnown", known, "queueFlags", queue.Flags,
                        "sessionAvailability", NativeDesktopState.Facts(), "active", queue.Active.ToInt64(), "focus",
                        queue.Focus.ToInt64(), "capture", queue.Capture.ToInt64(), "requestedInputDispatched", false)));
                }
                catch (System.IO.IOException)
                {
                }

                NativeInputAccess.RequireForeground();
                throw new Failure("input_unavailable",
                                  "Windows did not grant foreground activation; no requested input sent",
                                  "bring the intended window forward and read it again");
            }

            NoteVisualInput();
        }

        internal static INPUT Key(ushort key, bool up, bool unicode = false, bool extended = false)
        {
            return new INPUT { Type = 1, Data = new UNION { Keyboard = new KEY {
                                             Code = unicode ? (ushort)0 : key, Scan = unicode ? key : (ushort)0,
                                             Flags = (up ? 2u : 0u) | (unicode ? 4u : 0u) | (extended ? 1u : 0u)
                                         } } };
        }

        internal static INPUT Mouse(uint flags, int data = 0)
        {
            return new INPUT { Type = 0,
                               Data = new UNION { Mouse = new MOUSE { Flags = flags, Data = unchecked((uint)data) } } };
        }

        internal static void Send(INPUT[] inputs, Request r)
        {
            NativeGlobalInput.Require(r.GlobalInputAllowed);
            r.Sending();
            uint sent = SendInput((uint)inputs.Length, inputs, Marshal.SizeOf(typeof(INPUT)), r.GlobalInputAllowed);
            if (sent != inputs.Length)
                throw new Failure("execution_unknown",
                                  "SendInput accepted " + sent + "/" + inputs.Length +
                                      " events (possibly blocked by integrity level); not retried");
        }

        internal static void Release(INPUT input, bool globalInputAllowed)
        {
            SendInput(1, new[] { input }, Marshal.SizeOf(typeof(INPUT)), globalInputAllowed);
        }

        internal static void EditMessage(IntPtr h, uint message, IntPtr w, string value, Request r)
        {
            r.Sending();
            UIntPtr result;
            if (SendMessageTimeout(h, message, w, value, 2 | 32, 1000, out result) == IntPtr.Zero)
                throw new Failure("execution_unknown",
                                  "native edit did not reply; it may have executed and was not retried");
        }

        internal static int[] Selection(IntPtr h)
        {
            var a = Marshal.AllocHGlobal(4);
            var b = Marshal.AllocHGlobal(4);
            try
            {
                Marshal.WriteInt32(a, 0);
                Marshal.WriteInt32(b, 0);
                UIntPtr result;
                if (SendMessageTimeoutRaw(h, 0xB0, a, b, 2 | 32, 500, out result) == IntPtr.Zero)
                    return null;
                return new[] { Marshal.ReadInt32(a), Marshal.ReadInt32(b) };
            }
            finally
            {
                Marshal.FreeHGlobal(a);
                Marshal.FreeHGlobal(b);
            }
        }
    }
}
