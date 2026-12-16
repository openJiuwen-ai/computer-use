// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace ComputerUse.ChildSession
{
    /// <summary>
    /// Owns the MsRdp ActiveX connection that opens a Windows child session and
    /// keeps a non-activating preview alive for the MCP isolated-desktop path.
    /// </summary>
    internal static class Entry
    {
        [STAThread]
        private static int Main()
        {
#if PREVIEW_LAYOUT_TEST
            return PreviewLayoutTest.Run();
#else
            NativeDpi.Enable();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try
            {
                HostSettings.Load();
                using (var host = new SessionHost())
                {
                    host.Run();
                }
                return 0;
            }
            catch (Exception error)
            {
                HostLog.Write("ERROR " + error);
                return 1;
            }
#endif
        }
    }

    internal static class HostSettings
    {
        internal static string Account;
        internal static string Password;
        internal static string StartProgram;
        internal static string LogPath;
        internal static int Width;
        internal static int Height;
        internal static bool AutoSize;
        internal static int OwnerPid;
        internal static int PreviewSlot;
        internal static bool PreviewVisible;
        internal static bool TopMost;
        internal const int ScreenMargin = 16;

        internal static void Load()
        {
            Account = Require("CUA_CHILD_USER");
            Password = Require("CUA_CHILD_PASSWORD");
            StartProgram = Require("CUA_CHILD_START_PROGRAM");
            LogPath = Environment.GetEnvironmentVariable("CUA_CHILD_LOG") ?? "";
            AutoSize = Environment.GetEnvironmentVariable("CUA_CHILD_AUTO_SIZE") == "1";
            if (!AutoSize)
            {
                Width = ParseInt("CUA_CHILD_WIDTH", 1872);
                Height = ParseInt("CUA_CHILD_HEIGHT", 1248);
                if (Width < 320 || Height < 240)
                    throw new InvalidOperationException("Invalid isolated desktop size.");
            }
            OwnerPid = ParseInt("CUA_CHILD_OWNER_PID", 0);
            PreviewSlot = ParseInt("CUA_CHILD_PREVIEW_SLOT", 0) % 4;
            PreviewVisible = !string.Equals(
                Environment.GetEnvironmentVariable("CUA_CHILD_PREVIEW"), "hidden", StringComparison.OrdinalIgnoreCase);
            TopMost = Environment.GetEnvironmentVariable("CUA_CHILD_TOPMOST") == "1";
            HostLog.Path = LogPath;
        }

        // Largest client area whose window still fits on the work area.
        internal static Size FitOnScreen(Size work, Size chrome, int margin)
        {
            var width = Math.Max(320, work.Width - margin * 2 - Math.Max(0, chrome.Width));
            var height = Math.Max(240, work.Height - margin * 2 - Math.Max(0, chrome.Height));
            return new Size(width, height);
        }

        // Open at 1:1 when the desktop fits. Otherwise use the largest window that
        // still shows the whole desktop.
        internal static Size InitialPreviewClient(Size desktop, Size maxClient)
        {
            if (desktop.Width <= 0 || desktop.Height <= 0)
                return maxClient;
            if (desktop.Width <= maxClient.Width && desktop.Height <= maxClient.Height)
                return desktop;
            var scale = Math.Min(maxClient.Width / (float)desktop.Width, maxClient.Height / (float)desktop.Height);
            return new Size(
                Math.Max(1, (int)Math.Round(desktop.Width * scale)),
                Math.Max(1, (int)Math.Round(desktop.Height * scale)));
        }

        internal static float DpiScale()
        {
            return Math.Max(1f, NativeDpi.SystemDpi() / 96f);
        }

        private static string Require(string name)
        {
            var value = Environment.GetEnvironmentVariable(name);
            if (string.IsNullOrEmpty(value))
                throw new InvalidOperationException(name + " is empty.");
            return value;
        }

        private static int ParseInt(string name, int fallback)
        {
            int value;
            return int.TryParse(Environment.GetEnvironmentVariable(name), out value) ? value : fallback;
        }
    }

    internal static class HostLog
    {
        internal static string Path = "";

        internal static void Write(string message)
        {
            if (string.IsNullOrEmpty(Path))
                return;
            try
            {
                File.AppendAllText(Path, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + " " + message + "\n");
            }
            catch
            {
            }
        }
    }

    internal sealed class SessionHost : IDisposable
    {
        private readonly PreviewForm form;
        private readonly NativeDesktopHost desktop;
        private readonly RdpSurface surface;
        private readonly uint consoleSession;
        private object remote;
        private object advanced;
        private bool linked;
        private bool sessionPublished;
        private bool scaleHandlersArmed;
        private bool applyingPreview;
        private string lastPreviewPath;

        internal SessionHost()
        {
            consoleSession = NativeSession.ActiveConsole();
            form = new PreviewForm();
            desktop = new NativeDesktopHost();
            surface = new RdpSurface { Dock = DockStyle.None };
            form.Controls.Add(surface);
        }

        internal void Run()
        {
            HostLog.Write(
                "creator start user=" + HostSettings.Account
                + " size=" + HostSettings.Width + "x" + HostSettings.Height
                + (HostSettings.AutoSize ? " (screen)" : "")
                + " preview=" + HostSettings.PreviewVisible
                + " start=" + HostSettings.StartProgram);

            form.Show();
            desktop.Show();
            desktop.HideFromUser();
            ArmScaleHandlers();
            surface.CreateControl();
            remote = surface.ControlObject;
            ConfigureRemote();
            HostLog.Write("console session=" + consoleSession + " owner=" + HostSettings.OwnerPid);
            HostLog.Write("connect requested");
            Dynamic.Invoke(remote, "Connect");

            var started = DateTime.UtcNow;
            var lastHeartbeat = started;
            var lastPublishAttempt = DateTime.MinValue;
            while (true)
            {
                Application.DoEvents();
                Thread.Sleep(100);
                var state = Convert.ToInt32(Dynamic.Get(remote, "Connected"));
                if (state == 1 && !linked)
                {
                    linked = true;
                    HostLog.Write("connected");
                    form.AttachDesktopPreview(desktop);
                    ApplyPreviewScale();
                }
                // WTSGetChildSessionId can lag behind Connected; keep retrying until it appears.
                if (state == 1 && !sessionPublished
                    && (DateTime.UtcNow - lastPublishAttempt).TotalMilliseconds >= 200)
                {
                    lastPublishAttempt = DateTime.UtcNow;
                    sessionPublished = TryPublishChildSessionId();
                }
                if (state == 0 && linked)
                {
                    HostLog.Write("remote disconnected");
                    break;
                }
                if (!linked && (DateTime.UtcNow - started).TotalSeconds > 120)
                {
                    HostLog.Write("connect timeout");
                    break;
                }
                if (HostSettings.OwnerPid > 0 && !OwnerAlive(HostSettings.OwnerPid))
                {
                    HostLog.Write("owner exited");
                    break;
                }
                if ((DateTime.UtcNow - lastHeartbeat).TotalSeconds >= 15)
                {
                    HostLog.Write("alive connected=" + state);
                    lastHeartbeat = DateTime.UtcNow;
                }
                var current = NativeSession.ActiveConsole();
                if (current != consoleSession)
                {
                    HostLog.Write("console session changed from " + consoleSession + " to " + current + "; aborting");
                    break;
                }
            }
        }

        private void ArmScaleHandlers()
        {
            if (scaleHandlersArmed || !HostSettings.PreviewVisible)
                return;
            scaleHandlersArmed = true;
            form.ClientLayoutChanged += OnPreviewClientLayoutChanged;
        }

        private void OnPreviewClientLayoutChanged(object sender, EventArgs e)
        {
            if (linked && form.WindowState != FormWindowState.Minimized)
                ApplyPreviewScale();
        }

        private void ApplyPreviewScale()
        {
            if (advanced == null || !HostSettings.PreviewVisible || applyingPreview)
                return;
            applyingPreview = true;
            try
            {
                try
                {
                    // Native 1:1 whenever the preview client can hold the desktop.
                    // Scale with a live thumbnail only when the window is smaller.
                    Dynamic.Set(advanced, "SmartSizing", false);
                }
                catch (Exception error)
                {
                    HostLog.Write("SmartSizing: " + error.Message);
                }
                var desktopSize = new Size(HostSettings.Width, HostSettings.Height);
                // Measure the viewport after scrollbars are cleared so leftover
                // scroll chrome cannot shrink the fit decision.
                var fitClient = form.FitClientSize();
                var fits = fitClient.Width >= desktopSize.Width && fitClient.Height >= desktopSize.Height;
                if (fits)
                    ShowLiveDesktop(desktopSize);
                else
                    ShowScaledDesktop();
            }
            finally
            {
                applyingPreview = false;
            }
        }

        private void ShowLiveDesktop(Size desktopSize)
        {
            form.DetachDesktopPreview();
            if (surface.Parent != form)
                surface.Parent = form;
            surface.Dock = DockStyle.None;
            surface.Size = desktopSize;
            form.AutoScroll = false;
            form.AutoScrollMinSize = Size.Empty;
            surface.Location = new Point(
                Math.Max(0, (form.ClientSize.Width - desktopSize.Width) / 2),
                Math.Max(0, (form.ClientSize.Height - desktopSize.Height) / 2));
            surface.BringToFront();
            LogPreviewPath("preview live fit");
        }

        private void ShowScaledDesktop()
        {
            if (surface.Parent != desktop)
                surface.Parent = desktop;
            surface.Dock = DockStyle.Fill;
            desktop.Show();
            desktop.HideFromUser();
            form.AutoScroll = false;
            form.AutoScrollMinSize = Size.Empty;
            form.AttachDesktopPreview(desktop);
            LogPreviewPath("preview scaled fit");
        }

        private void LogPreviewPath(string path)
        {
            if (lastPreviewPath == path)
                return;
            lastPreviewPath = path;
            HostLog.Write(path);
        }

        private void ConfigureRemote()
        {
            Dynamic.Set(remote, "Server", "localhost");
            Dynamic.Set(remote, "DesktopWidth", HostSettings.Width);
            Dynamic.Set(remote, "DesktopHeight", HostSettings.Height);
            Dynamic.Set(remote, "ColorDepth", 32);
            Dynamic.Set(remote, "UserName", HostSettings.Account);
            RdpOptions.ApplyPassword(remote, HostSettings.Password);

            advanced = Dynamic.Get(remote, "AdvancedSettings9");
            Dynamic.Set(advanced, "AuthenticationServiceClass", "vs-debug");
            Dynamic.Set(advanced, "EnableCredSspSupport", true);
            Dynamic.Set(advanced, "AuthenticationLevel", 0);
            Dynamic.Set(advanced, "NetworkConnectionType", 6);
            Dynamic.Set(advanced, "NegotiateSecurityLayer", false);
            // Connect with SmartSizing; the fit layout is applied after Connected.
            Dynamic.Set(advanced, "SmartSizing", true);
            foreach (var name in new[]
            {
                "RedirectClipboard", "RedirectPrinters", "RedirectSmartCards", "RedirectDrives", "RedirectDevices"
            })
            {
                try
                {
                    Dynamic.Set(advanced, name, false);
                }
                catch (Exception error)
                {
                    HostLog.Write(name + ": " + error.Message);
                }
            }

            var secured = Dynamic.Get(remote, "SecuredSettings");
            Dynamic.Set(secured, "StartProgram", HostSettings.StartProgram);
            if (!string.IsNullOrEmpty(HostSettings.LogPath))
                Dynamic.Set(secured, "WorkDir", Path.GetDirectoryName(HostSettings.LogPath));

            HostLog.Write("allow prompting start");
            try
            {
                RdpOptions.SuppressCredentialPrompt(remote);
                HostLog.Write("allow prompting ok");
            }
            catch (Exception error)
            {
                HostLog.Write("AllowPromptingForCredentials: " + error.Message);
            }

            RdpOptions.EnableChildSession(remote, true);
            if (!RdpOptions.IsChildSession(remote))
                throw new InvalidOperationException(
                    "ConnectToChildSession was not accepted; refusing to connect as a normal RDP session.");
        }

        private static bool OwnerAlive(int pid)
        {
            try
            {
                return System.Diagnostics.Process.GetProcessById(pid) != null;
            }
            catch
            {
                return false;
            }
        }

        private static bool TryPublishChildSessionId()
        {
            try
            {
                if (string.IsNullOrEmpty(HostSettings.LogPath))
                    return false;
                uint child;
                if (!NativeSession.ChildSession(out child) || child == 0 || child == 0xFFFFFFFFu)
                    return false;
                var sessionFile = Path.Combine(Path.GetDirectoryName(HostSettings.LogPath) ?? "", "session");
                File.WriteAllText(sessionFile, child.ToString());
                HostLog.Write("child session=" + child);
                return true;
            }
            catch (Exception error)
            {
                HostLog.Write("child session id failed: " + error.Message);
                return false;
            }
        }

        private void CloseRemote()
        {
            try
            {
                if (remote != null)
                    Dynamic.Invoke(remote, "Disconnect");
            }
            catch
            {
            }
            try
            {
                form.Close();
            }
            catch
            {
            }
            try
            {
                if (string.IsNullOrEmpty(HostSettings.LogPath))
                    return;
                var sessionFile = Path.Combine(Path.GetDirectoryName(HostSettings.LogPath) ?? "", "session");
                if (!File.Exists(sessionFile))
                    return;
                int child;
                if (!int.TryParse(File.ReadAllText(sessionFile).Trim(), out child))
                    return;
                if (consoleSession == 0 || child == consoleSession)
                    return;
                var logoff = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "logoff.exe");
                var process = System.Diagnostics.Process.Start(logoff, child.ToString());
                if (process != null)
                    process.WaitForExit(5000);
                HostLog.Write("logged off session " + child);
            }
            catch (Exception error)
            {
                HostLog.Write("logoff failed: " + error.Message);
            }
            finally
            {
                HostLog.Write("creator exit");
            }
        }

        public void Dispose()
        {
            form.DetachDesktopPreview();
            CloseRemote();
            desktop.Dispose();
            form.Dispose();
            surface.Dispose();
        }
    }

    internal sealed class PreviewForm : Form
    {
        internal PreviewForm()
        {
            Text = "Computer Use - isolated desktop";
            ShowInTaskbar = true;
            StartPosition = FormStartPosition.Manual;
            LayoutPreview();
        }

        private Size MeasureChrome()
        {
            FormBorderStyle = FormBorderStyle.Sizable;
            MaximizeBox = true;
            MinimizeBox = true;
            ClientSize = new Size(320, 240);
            return new Size(
                Math.Max(0, Width - ClientSize.Width),
                Math.Max(0, Height - ClientSize.Height));
        }

        private void LayoutPreview()
        {
            var screen = Screen.PrimaryScreen;
            var work = screen != null ? screen.WorkingArea : new Rectangle(0, 0, 1872, 1248);
            FormBorderStyle = FormBorderStyle.Sizable;
            MaximizeBox = true;
            MinimizeBox = true;
            SizeGripStyle = SizeGripStyle.Show;
            var chrome = MeasureChrome();
            if (HostSettings.AutoSize)
            {
                var fitted = HostSettings.FitOnScreen(work.Size, chrome, HostSettings.ScreenMargin);
                HostSettings.Width = fitted.Width;
                HostSettings.Height = fitted.Height;
            }
            if (!HostSettings.PreviewVisible)
            {
                FormBorderStyle = FormBorderStyle.None;
                MaximizeBox = false;
                ClientSize = new Size(320, 200);
                Location = new Point(-32000, -32000);
                Opacity = 0;
                return;
            }
            MinimumSize = new Size(
                Math.Max(360, (int)Math.Round(360 * HostSettings.DpiScale())),
                Math.Max(280, (int)Math.Round(280 * HostSettings.DpiScale())));
            var maxClient = HostSettings.FitOnScreen(work.Size, chrome, HostSettings.ScreenMargin);
            var client = HostSettings.InitialPreviewClient(
                new Size(HostSettings.Width, HostSettings.Height), maxClient);
            ClientSize = client;
            if (HostSettings.AutoSize)
            {
                HostSettings.Width = ClientSize.Width;
                HostSettings.Height = ClientSize.Height;
            }
            var outerWidth = ClientSize.Width + chrome.Width;
            var left = work.Right - HostSettings.ScreenMargin - outerWidth;
            left -= HostSettings.PreviewSlot * 24;
            if (left < work.Left + HostSettings.ScreenMargin)
                left = work.Left + HostSettings.ScreenMargin;
            Location = new Point(left, work.Top + HostSettings.ScreenMargin);
            TopMost = HostSettings.TopMost;
        }

        protected override bool ShowWithoutActivation
        {
            get { return true; }
        }

        protected override CreateParams CreateParams
        {
            get
            {
                var parameters = base.CreateParams;
                parameters.ExStyle |= 0x08000000; // WS_EX_NOACTIVATE
                return parameters;
            }
        }

        internal const int WmMouseActivate = 0x0021;
        internal const int WmNcLButtonDblClk = 0x00A3;
        internal const int HtClient = 1;
        internal const int HtCaption = 2;
        internal const int HtHScroll = 6;
        internal const int HtVScroll = 7;
        internal const int MaActivate = 1;
        internal const int MaNoActivate = 3;

        internal static int HitTest(IntPtr lParam)
        {
            return unchecked((short)((long)lParam & 0xFFFF));
        }

        internal static int MouseActivateResult(int hitTest)
        {
            // Keep the RDP picture and scrollbars from stealing the main desktop focus.
            if (hitTest == HtClient || hitTest == HtHScroll || hitTest == HtVScroll)
                return MaNoActivate;
            return MaActivate;
        }

        private Rectangle lockedBounds;
        private FormWindowState lockedState;
        private bool boundsLocked;
        private IntPtr thumbnail;
        private NativeDesktopHost desktopSource;

        internal Size FitClientSize()
        {
            if (AutoScroll || AutoScrollMinSize.Width > 0 || AutoScrollMinSize.Height > 0)
            {
                AutoScroll = false;
                AutoScrollMinSize = Size.Empty;
            }
            return ClientSize;
        }

        internal static Rectangle FitInside(Size source, Size dest)
        {
            if (source.Width <= 0 || source.Height <= 0 || dest.Width <= 0 || dest.Height <= 0)
                return new Rectangle(Point.Empty, dest);
            var scale = Math.Min(dest.Width / (float)source.Width, dest.Height / (float)source.Height);
            var width = Math.Max(1, (int)Math.Round(source.Width * scale));
            var height = Math.Max(1, (int)Math.Round(source.Height * scale));
            return new Rectangle((dest.Width - width) / 2, (dest.Height - height) / 2, width, height);
        }

        internal void AttachDesktopPreview(NativeDesktopHost source)
        {
            desktopSource = source;
            if (!HostSettings.PreviewVisible || source == null || !IsHandleCreated || !source.IsHandleCreated)
                return;
            DetachDesktopPreview();
            desktopSource = source;
            var hr = DwmPreview.Register(Handle, source.Handle, out thumbnail);
            if (hr != 0)
            {
                thumbnail = IntPtr.Zero;
                HostLog.Write("preview thumbnail register failed: 0x" + hr.ToString("X"));
                return;
            }
            HostLog.Write("preview thumbnail attached");
            LayoutDesktopPreview();
        }

        internal void DetachDesktopPreview()
        {
            if (thumbnail == IntPtr.Zero)
                return;
            DwmPreview.Unregister(thumbnail);
            thumbnail = IntPtr.Zero;
        }

        internal void LayoutDesktopPreview()
        {
            if (!HostSettings.PreviewVisible)
                return;
            AutoScroll = false;
            AutoScrollMinSize = Size.Empty;
            AutoScrollPosition = Point.Empty;
            if (thumbnail == IntPtr.Zero)
                return;
            var desktopSize = new Size(HostSettings.Width, HostSettings.Height);
            var dest = FitInside(desktopSize, ClientSize);
            var hr = DwmPreview.Place(thumbnail, dest);
            if (hr != 0)
                HostLog.Write("preview thumbnail layout failed: 0x" + hr.ToString("X"));
        }

        internal event EventHandler ClientLayoutChanged;

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            RaiseClientLayoutChanged();
        }

        protected override void OnScroll(ScrollEventArgs se)
        {
            base.OnScroll(se);
            RaiseClientLayoutChanged();
        }

        private void RaiseClientLayoutChanged()
        {
            var handler = ClientLayoutChanged;
            if (handler != null)
                handler(this, EventArgs.Empty);
        }

        internal void LockPreviewBounds()
        {
            lockedState = WindowState;
            lockedBounds = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
            boundsLocked = true;
        }

        internal void RestorePreviewBounds()
        {
            if (!boundsLocked)
                return;
            // Layout restore must not undo an explicit minimize.
            if (WindowState == FormWindowState.Minimized || lockedState == FormWindowState.Minimized)
                return;
            if (lockedState == FormWindowState.Maximized)
            {
                if (WindowState != FormWindowState.Maximized)
                    WindowState = FormWindowState.Maximized;
                return;
            }
            if (WindowState != FormWindowState.Normal)
                WindowState = FormWindowState.Normal;
            if (Bounds != lockedBounds)
                Bounds = lockedBounds;
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == WmMouseActivate)
            {
                m.Result = (IntPtr)MouseActivateResult(HitTest(m.LParam));
                return;
            }
            base.WndProc(ref m);
        }

        protected override void Dispose(bool disposing)
        {
            DetachDesktopPreview();
            base.Dispose(disposing);
        }
    }

    internal static class NativeDpi
    {
        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr value);

        [DllImport("user32.dll")]
        private static extern int GetDpiForSystem();

        internal static void Enable()
        {
            try
            {
                SetProcessDpiAwarenessContext(new IntPtr(-4));
            }
            catch
            {
            }
        }

        internal static int SystemDpi()
        {
            try
            {
                var dpi = GetDpiForSystem();
                return dpi > 0 ? dpi : 96;
            }
            catch
            {
                return 96;
            }
        }
    }

    internal sealed class NativeDesktopHost : Form
    {
        private const int DwmwaCloak = 13;
        private const int HwndBottom = 1;
        private const uint SwpNoActivate = 0x0010;
        private const uint SwpNoMove = 0x0002;
        private const uint SwpNoSize = 0x0001;

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);

        [DllImport("user32.dll")]
        private static extern bool SetWindowPos(IntPtr hwnd, IntPtr insertAfter, int x, int y, int cx, int cy, uint flags);

        internal NativeDesktopHost()
        {
            Text = "Computer Use - isolated desktop source";
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            FormBorderStyle = FormBorderStyle.None;
            ClientSize = new Size(HostSettings.Width, HostSettings.Height);
            // DWM stops composing fully off-screen windows, so keep the native
            // framebuffer on-screen and hide it from the user instead.
            var work = Screen.PrimaryScreen.WorkingArea;
            Location = new Point(work.Left, work.Top);
            Opacity = 0;
        }

        internal void HideFromUser()
        {
            if (!IsHandleCreated)
                return;
            var cloak = 1;
            DwmSetWindowAttribute(Handle, DwmwaCloak, ref cloak, sizeof(int));
            SetWindowPos(Handle, (IntPtr)HwndBottom, 0, 0, 0, 0, SwpNoMove | SwpNoSize | SwpNoActivate);
        }

        protected override bool ShowWithoutActivation
        {
            get { return true; }
        }

        protected override CreateParams CreateParams
        {
            get
            {
                var parameters = base.CreateParams;
                parameters.ExStyle |= 0x08000000; // WS_EX_NOACTIVATE
                parameters.ExStyle |= 0x00000080; // WS_EX_TOOLWINDOW
                parameters.ExStyle |= 0x00000020; // WS_EX_TRANSPARENT
                return parameters;
            }
        }
    }

    internal static class DwmPreview
    {
        private const int DestRect = 0x00000001;
        private const int Opacity = 0x00000004;
        private const int Visible = 0x00000008;
        private const int SourceClientAreaOnly = 0x00000010;

        [DllImport("dwmapi.dll")]
        private static extern int DwmRegisterThumbnail(IntPtr dest, IntPtr src, out IntPtr thumb);

        [DllImport("dwmapi.dll")]
        private static extern int DwmUnregisterThumbnail(IntPtr thumb);

        [DllImport("dwmapi.dll")]
        private static extern int DwmUpdateThumbnailProperties(IntPtr thumb, ref ThumbnailProperties props);

        [StructLayout(LayoutKind.Sequential)]
        private struct NativeRect
        {
            internal int Left;
            internal int Top;
            internal int Right;
            internal int Bottom;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct ThumbnailProperties
        {
            internal int Flags;
            internal NativeRect Destination;
            internal NativeRect Source;
            internal byte Opacity;
            [MarshalAs(UnmanagedType.Bool)]
            internal bool Visible;
            [MarshalAs(UnmanagedType.Bool)]
            internal bool SourceClientAreaOnly;
        }

        internal static int Register(IntPtr dest, IntPtr src, out IntPtr thumb)
        {
            return DwmRegisterThumbnail(dest, src, out thumb);
        }

        internal static void Unregister(IntPtr thumb)
        {
            if (thumb != IntPtr.Zero)
                DwmUnregisterThumbnail(thumb);
        }

        internal static int Place(IntPtr thumb, Rectangle dest)
        {
            var props = new ThumbnailProperties
            {
                Flags = DestRect | Opacity | Visible | SourceClientAreaOnly,
                Destination = new NativeRect
                {
                    Left = dest.Left,
                    Top = dest.Top,
                    Right = dest.Right,
                    Bottom = dest.Bottom
                },
                Opacity = 255,
                Visible = true,
                SourceClientAreaOnly = true
            };
            return DwmUpdateThumbnailProperties(thumb, ref props);
        }
    }

    internal sealed class RdpSurface : AxHost
    {
        // MsTscAx ProgID CLSID used by the in-box Remote Desktop ActiveX control.
        internal RdpSurface()
            : base("8B918B82-7985-4C24-89DF-C33AD2BBFBCD")
        {
        }

        internal object ControlObject
        {
            get { return GetOcx(); }
        }
    }

    internal static class RdpOptions
    {
        [ComImport, Guid("c1e6743a-41c1-4a74-832a-0dd06c1c7a0e"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IClearTextPassword
        {
            void put_ClearTextPassword([MarshalAs(UnmanagedType.BStr)] string password);
        }

        [ComImport, Guid("302d8188-0052-4807-806a-362b628f9ac5"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IExtendedProperties
        {
            void put_Property([MarshalAs(UnmanagedType.BStr)] string name, [In] ref object value);
            void get_Property([MarshalAs(UnmanagedType.BStr)] string name, [Out, MarshalAs(UnmanagedType.Struct)] out object value);
        }

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int PutBool(IntPtr self, short value);

        internal static void ApplyPassword(object control, string password)
        {
            ((IClearTextPassword)control).put_ClearTextPassword(password);
        }

        internal static void EnableChildSession(object control, bool enabled)
        {
            var settings = (IExtendedProperties)control;
            object boxed = enabled;
            settings.put_Property("ConnectToChildSession", ref boxed);
        }

        internal static bool IsChildSession(object control)
        {
            var settings = (IExtendedProperties)control;
            object value;
            settings.get_Property("ConnectToChildSession", out value);
            return value is bool && (bool)value;
        }

        // Slot 63 is the runtime put_AllowPromptingForCredentials accessor on
        // IMsRdpClientNonScriptable5 for the in-box control used by this product.
        internal static void SuppressCredentialPrompt(object control)
        {
            var iid = new Guid("4f6996d5-d7b1-412c-b0ff-063718566907");
            var unknown = Marshal.GetIUnknownForObject(control);
            IntPtr settings;
            var hr = Marshal.QueryInterface(unknown, ref iid, out settings);
            Marshal.Release(unknown);
            if (hr != 0)
                throw new COMException("QueryInterface(IMsRdpClientNonScriptable5) failed", hr);
            try
            {
                var table = Marshal.ReadIntPtr(settings);
                var entry = Marshal.ReadIntPtr(table, 63 * IntPtr.Size);
                var put = (PutBool)Marshal.GetDelegateForFunctionPointer(entry, typeof(PutBool));
                hr = put(settings, 0);
                if (hr != 0)
                    throw new COMException("put_AllowPromptingForCredentials failed", hr);
            }
            finally
            {
                Marshal.Release(settings);
            }
        }
    }

    internal static class Dynamic
    {
        internal static object Get(object target, string name)
        {
            return target.GetType().InvokeMember(
                name,
                System.Reflection.BindingFlags.GetProperty,
                null,
                target,
                null);
        }

        internal static void Set(object target, string name, object value)
        {
            target.GetType().InvokeMember(
                name,
                System.Reflection.BindingFlags.SetProperty,
                null,
                target,
                new[] { value });
        }

        internal static void Invoke(object target, string name)
        {
            target.GetType().InvokeMember(
                name,
                System.Reflection.BindingFlags.InvokeMethod,
                null,
                target,
                null);
        }
    }

    internal static class NativeSession
    {
        [DllImport("kernel32.dll")]
        private static extern uint WTSGetActiveConsoleSessionId();

        [DllImport("wtsapi32.dll", SetLastError = true)]
        private static extern bool WTSGetChildSessionId(out uint sessionId);

        internal static uint ActiveConsole()
        {
            return WTSGetActiveConsoleSessionId();
        }

        internal static bool ChildSession(out uint sessionId)
        {
            return WTSGetChildSessionId(out sessionId);
        }
    }

#if PREVIEW_LAYOUT_TEST
    internal static class PreviewLayoutTest
    {
        [DllImport("user32.dll")]
        private static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);

        [DllImport("user32.dll")]
        private static extern bool IsZoomed(IntPtr hWnd);

        internal static int Run()
        {
            Application.EnableVisualStyles();
            Environment.SetEnvironmentVariable("CUA_CHILD_USER", "preview-test");
            Environment.SetEnvironmentVariable("CUA_CHILD_PASSWORD", "preview-test");
            Environment.SetEnvironmentVariable("CUA_CHILD_START_PROGRAM", "explorer.exe");
            Environment.SetEnvironmentVariable("CUA_CHILD_PREVIEW", "visible");
            HostSettings.Load();

            if (PreviewForm.MouseActivateResult(PreviewForm.HtClient) != PreviewForm.MaNoActivate)
                throw new InvalidOperationException("client clicks must not activate the preview");
            if (PreviewForm.MouseActivateResult(PreviewForm.HtCaption) != PreviewForm.MaActivate)
                throw new InvalidOperationException("caption clicks must be able to focus the preview");

            var form = new PreviewForm();
            var surface = new Panel { Dock = DockStyle.Fill };
            form.Controls.Add(surface);
            form.Show();
            Application.DoEvents();
            var unscrolled = form.ClientSize;
            form.AutoScroll = true;
            form.AutoScrollMinSize = new Size(unscrolled.Width + 400, unscrolled.Height + 400);
            Application.DoEvents();
            if (form.ClientSize.Width >= unscrolled.Width && form.ClientSize.Height >= unscrolled.Height)
                throw new InvalidOperationException("scrollbars must shrink the preview client");
            if (form.FitClientSize() != unscrolled)
                throw new InvalidOperationException("fit must measure the preview client without scrollbars");
            form.LockPreviewBounds();
            var kept = form.Bounds;
            form.Bounds = new Rectangle(kept.X, kept.Y, kept.Width + 400, kept.Height + 300);
            form.RestorePreviewBounds();
            Application.DoEvents();
            if (form.Bounds != kept)
                throw new InvalidOperationException("layout restore must put back the preview window size");
            if (form.FormBorderStyle != FormBorderStyle.Sizable || !form.MaximizeBox)
                throw new InvalidOperationException("preview window must be resizable");
            var resized = new Rectangle(
                form.Bounds.X,
                form.Bounds.Y,
                Math.Max(form.MinimumSize.Width, form.Bounds.Width - 80),
                Math.Max(form.MinimumSize.Height, form.Bounds.Height - 60));
            form.Bounds = resized;
            Application.DoEvents();
            if (form.WindowState != FormWindowState.Normal
                || form.Bounds.Width != resized.Width
                || form.Bounds.Height != resized.Height)
                throw new InvalidOperationException("resized preview bounds did not stick");
            form.WindowState = FormWindowState.Minimized;
            Application.DoEvents();
            form.RestorePreviewBounds();
            Application.DoEvents();
            if (form.WindowState != FormWindowState.Minimized)
                throw new InvalidOperationException("minimize must stay minimized");
            form.WindowState = FormWindowState.Normal;
            Application.DoEvents();
            var screenFit = HostSettings.FitOnScreen(new Size(1560, 992), new Size(16, 39), 16);
            if (screenFit.Width != 1512 || screenFit.Height != 921)
                throw new InvalidOperationException("automatic desktop must use the work area left after chrome and margin");
            if (screenFit.Width + 16 + 32 > 1560 || screenFit.Height + 39 + 32 > 992)
                throw new InvalidOperationException("automatic desktop must leave room for the preview frame");
            var tiny = HostSettings.FitOnScreen(new Size(100, 100), new Size(40, 80), 16);
            if (tiny.Width != 320 || tiny.Height != 240)
                throw new InvalidOperationException("automatic desktop must stay at least 320x240");
            var opened = HostSettings.InitialPreviewClient(new Size(800, 600), new Size(1512, 921));
            if (opened.Width != 800 || opened.Height != 600)
                throw new InvalidOperationException("a desktop that fits must open at 1:1");
            var shrunk = HostSettings.InitialPreviewClient(new Size(1872, 1248), new Size(1512, 921));
            if (shrunk.Width != 1382 || shrunk.Height != 921)
                throw new InvalidOperationException("a desktop larger than the screen must open scaled to the work area");

            var fitted = PreviewForm.FitInside(new Size(1872, 1248), new Size(960, 640));
            if (fitted.Width != 960 || fitted.Height != 640 || fitted.X != 0 || fitted.Y != 0)
                throw new InvalidOperationException("fit must scale the whole desktop into the current preview window");
            var letterbox = PreviewForm.FitInside(new Size(1872, 1248), new Size(960, 500));
            if (letterbox.Width != 750 || letterbox.Height != 500 || letterbox.X != 105)
                throw new InvalidOperationException("fit must letterbox instead of cropping the desktop");

            var client = (IntPtr)((12 << 16) | 12);
            SendMessage(surface.Handle, 0x0201, (IntPtr)1, client);
            SendMessage(surface.Handle, 0x0203, (IntPtr)1, client);
            Application.DoEvents();
            if (IsZoomed(form.Handle) || form.WindowState == FormWindowState.Maximized)
                throw new InvalidOperationException("client double-click maximized the preview");

            form.WindowState = FormWindowState.Maximized;
            Application.DoEvents();
            if (form.WindowState != FormWindowState.Maximized && !IsZoomed(form.Handle))
                throw new InvalidOperationException("preview window did not maximize");
            form.WindowState = FormWindowState.Normal;
            Application.DoEvents();
            if (form.WindowState != FormWindowState.Normal)
                throw new InvalidOperationException("preview window did not restore from maximized");

            SendMessage(form.Handle, PreviewForm.WmNcLButtonDblClk, (IntPtr)PreviewForm.HtCaption, IntPtr.Zero);
            Application.DoEvents();

            var activateClient = SendMessage(
                form.Handle,
                PreviewForm.WmMouseActivate,
                IntPtr.Zero,
                (IntPtr)(PreviewForm.HtClient | (0x0201 << 16)));
            if (activateClient.ToInt32() != PreviewForm.MaNoActivate)
                throw new InvalidOperationException("clicking the preview surface activated the window");
            var activateCaption = SendMessage(
                form.Handle,
                PreviewForm.WmMouseActivate,
                IntPtr.Zero,
                (IntPtr)(PreviewForm.HtCaption | (0x0201 << 16)));
            if (activateCaption.ToInt32() != PreviewForm.MaActivate)
                throw new InvalidOperationException("clicking the caption did not allow keyboard focus");

            form.Close();

            Environment.SetEnvironmentVariable("CUA_CHILD_AUTO_SIZE", "1");
            HostSettings.Load();
            var automatic = new PreviewForm();
            automatic.Show();
            Application.DoEvents();
            var area = Screen.PrimaryScreen.WorkingArea;
            if (automatic.Bounds.Left < area.Left || automatic.Bounds.Top < area.Top
                || automatic.Bounds.Right > area.Right || automatic.Bounds.Bottom > area.Bottom)
                throw new InvalidOperationException("automatic preview must fit the working area");
            if (HostSettings.Width != automatic.ClientSize.Width || HostSettings.Height != automatic.ClientSize.Height)
                throw new InvalidOperationException("automatic desktop must match the preview client");
            if (HostSettings.Width < 320 || HostSettings.Height < 240)
                throw new InvalidOperationException("automatic desktop is below the minimum size");
            automatic.Close();
            Console.WriteLine("preview layout ok");
            return 0;
        }
    }
#endif
}
