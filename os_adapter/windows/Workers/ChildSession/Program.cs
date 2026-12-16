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
#if PREVIEW_SCALE_TEST
            return PreviewScaleToggleTest.Run();
#else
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
        internal const string ScalePixel = "pixel";
        internal const string ScaleFit = "fit";

        internal static string Account;
        internal static string Password;
        internal static string StartProgram;
        internal static string LogPath;
        internal static int Width;
        internal static int Height;
        internal static int OwnerPid;
        internal static int PreviewSlot;
        // Preview window client width in pixels. The isolated desktop itself stays
        // at Width×Height; this only controls how large the main-desktop viewport is.
        internal static int PreviewWidth;
        internal static bool PreviewVisible;
        internal static bool TopMost;
        // fit = SmartSizing overview (default). pixel = 1:1 after Connected (sharp).
        internal static string PreviewScale;

        internal static void Load()
        {
            Account = Require("CUA_CHILD_USER");
            Password = Require("CUA_CHILD_PASSWORD");
            StartProgram = Require("CUA_CHILD_START_PROGRAM");
            LogPath = Environment.GetEnvironmentVariable("CUA_CHILD_LOG") ?? "";
            Width = ParseInt("CUA_CHILD_WIDTH", 1872);
            Height = ParseInt("CUA_CHILD_HEIGHT", 1248);
            OwnerPid = ParseInt("CUA_CHILD_OWNER_PID", 0);
            PreviewSlot = ParseInt("CUA_CHILD_PREVIEW_SLOT", 0) % 4;
            PreviewWidth = Math.Max(320, ParseInt("CUA_CHILD_PREVIEW_WIDTH", 960));
            PreviewVisible = !string.Equals(
                Environment.GetEnvironmentVariable("CUA_CHILD_PREVIEW"), "hidden", StringComparison.OrdinalIgnoreCase);
            TopMost = Environment.GetEnvironmentVariable("CUA_CHILD_TOPMOST") == "1";
            var scale = Environment.GetEnvironmentVariable("CUA_CHILD_PREVIEW_SCALE");
            PreviewScale = string.Equals(scale, ScalePixel, StringComparison.OrdinalIgnoreCase) ? ScalePixel : ScaleFit;
            if (Width < 320 || Height < 240)
                throw new InvalidOperationException("Invalid isolated desktop size.");
            HostLog.Path = LogPath;
        }

        internal static bool IsPixelScale()
        {
            return PreviewScale == ScalePixel;
        }

        internal static void ToggleScale()
        {
            PreviewScale = IsPixelScale() ? ScaleFit : ScalePixel;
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
        private readonly RdpSurface surface;
        private readonly uint consoleSession;
        private object remote;
        private object advanced;
        private bool linked;
        private bool sessionPublished;
        private bool scaleHandlersArmed;

        internal SessionHost()
        {
            consoleSession = NativeSession.ActiveConsole();
            form = new PreviewForm();
            surface = new RdpSurface { Dock = DockStyle.Fill };
            form.Controls.Add(surface);
        }

        internal void Run()
        {
            HostLog.Write(
                "creator start user=" + HostSettings.Account
                + " size=" + HostSettings.Width + "x" + HostSettings.Height
                + " preview=" + HostSettings.PreviewVisible
                + " preview_width=" + HostSettings.PreviewWidth
                + " preview_scale=" + HostSettings.PreviewScale
                + " start=" + HostSettings.StartProgram);

            form.Show();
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
                    ApplyPreviewScale();
                    UpdateTitle();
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
                    HostLog.Write("alive connected=" + state + " scale=" + HostSettings.PreviewScale);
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
            form.ScaleToggleRequested += OnPreviewScaleToggleRequested;
        }

        private void OnPreviewScaleToggleRequested(object sender, EventArgs e)
        {
            TogglePreviewScale();
        }

        private void TogglePreviewScale()
        {
            HostSettings.ToggleScale();
            ApplyPreviewScale();
            UpdateTitle();
            HostLog.Write("preview_scale toggled to " + HostSettings.PreviewScale);
        }

        private void UpdateTitle()
        {
            if (!HostSettings.PreviewVisible)
            {
                form.Text = "Computer Use - isolated desktop";
                return;
            }
            form.Text = HostSettings.IsPixelScale()
                ? "Computer Use - isolated desktop (pixel 1:1; F2 for fit)"
                : "Computer Use - isolated desktop (fit; F2 for pixel)";
        }

        private void ApplyPreviewScale()
        {
            if (advanced == null || !HostSettings.PreviewVisible)
                return;
            try
            {
                Dynamic.Set(advanced, "SmartSizing", !HostSettings.IsPixelScale());
            }
            catch (Exception error)
            {
                HostLog.Write("SmartSizing: " + error.Message);
            }
            if (HostSettings.IsPixelScale())
            {
                form.AutoScroll = true;
                surface.Dock = DockStyle.None;
                surface.Location = Point.Empty;
                surface.Size = new Size(HostSettings.Width, HostSettings.Height);
            }
            else
            {
                form.AutoScroll = false;
                surface.Dock = DockStyle.Fill;
            }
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
            // Connect always with SmartSizing; pixel layout is applied after Connected.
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
            CloseRemote();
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

        private void LayoutPreview()
        {
            if (!HostSettings.PreviewVisible)
            {
                FormBorderStyle = FormBorderStyle.None;
                ClientSize = new Size(320, 200);
                Location = new Point(-32000, -32000);
                Opacity = 0;
                return;
            }
            var work = Screen.PrimaryScreen.WorkingArea;
            // Cap to the working area so a large CUA_CHILD_PREVIEW_WIDTH still fits.
            var previewWidth = Math.Min(HostSettings.PreviewWidth, Math.Max(320, work.Width - 48));
            var previewHeight = Math.Max(240, previewWidth * HostSettings.Height / HostSettings.Width);
            if (previewHeight > work.Height - 48)
            {
                previewHeight = Math.Max(240, work.Height - 48);
                previewWidth = Math.Max(320, previewHeight * HostSettings.Width / HostSettings.Height);
            }
            // Sizable + maximize: RDP surface is Dock.Fill, so enlarging scales the
            // same session framebuffer instead of staying stuck at a soft 520px strip.
            FormBorderStyle = FormBorderStyle.Sizable;
            MaximizeBox = true;
            MinimumSize = new Size(360, 280);
            ClientSize = new Size(previewWidth, previewHeight);
            var left = work.Right - previewWidth - 24 - HostSettings.PreviewSlot * (previewWidth + 16);
            if (left < work.Left)
                left = work.Left + 24;
            Location = new Point(left, work.Top + 24);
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

        internal event EventHandler ScaleToggleRequested;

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

        internal static bool IsCaptionDoubleClick(int msg, IntPtr wParam)
        {
            return msg == WmNcLButtonDblClk && HitTest(wParam) == HtCaption;
        }

        internal static int MouseActivateResult(int hitTest)
        {
            // Keep the RDP picture and scrollbars from stealing the main desktop focus.
            if (hitTest == HtClient || hitTest == HtHScroll || hitTest == HtVScroll)
                return MaNoActivate;
            return MaActivate;
        }

        internal void RequestScaleToggle()
        {
            var handler = ScaleToggleRequested;
            if (handler != null)
                handler(this, EventArgs.Empty);
        }

        internal bool TryProcessToggleKey(Keys keyData)
        {
            if (keyData != Keys.F2)
                return false;
            RequestScaleToggle();
            return true;
        }

        protected override bool ProcessCmdKey(ref Message msg, Keys keyData)
        {
            if (TryProcessToggleKey(keyData))
                return true;
            return base.ProcessCmdKey(ref msg, keyData);
        }

        protected override void WndProc(ref Message m)
        {
            if (IsCaptionDoubleClick(m.Msg, m.WParam))
            {
                RequestScaleToggle();
                m.Result = IntPtr.Zero;
                return;
            }
            if (m.Msg == WmMouseActivate)
            {
                m.Result = (IntPtr)MouseActivateResult(HitTest(m.LParam));
                return;
            }
            base.WndProc(ref m);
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

#if PREVIEW_SCALE_TEST
    internal static class PreviewScaleToggleTest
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
            Environment.SetEnvironmentVariable("CUA_CHILD_PREVIEW_SCALE", "fit");
            HostSettings.Load();

            if (PreviewForm.MouseActivateResult(PreviewForm.HtClient) != PreviewForm.MaNoActivate)
                throw new InvalidOperationException("client clicks must not activate the preview");
            if (PreviewForm.MouseActivateResult(PreviewForm.HtCaption) != PreviewForm.MaActivate)
                throw new InvalidOperationException("caption clicks must be able to focus the preview for F2");
            if (!PreviewForm.IsCaptionDoubleClick(PreviewForm.WmNcLButtonDblClk, (IntPtr)PreviewForm.HtCaption))
                throw new InvalidOperationException("caption double-click was not recognized");
            if (PreviewForm.IsCaptionDoubleClick(0x0203, (IntPtr)PreviewForm.HtCaption))
                throw new InvalidOperationException("client double-click must not be treated as caption toggle");

            var form = new PreviewForm();
            var surface = new Panel { Dock = DockStyle.Fill };
            form.Controls.Add(surface);
            var toggles = 0;
            form.ScaleToggleRequested += (sender, args) =>
            {
                toggles++;
                HostSettings.ToggleScale();
            };
            form.Show();
            Application.DoEvents();

            var client = (IntPtr)((12 << 16) | 12);
            SendMessage(surface.Handle, 0x0201, (IntPtr)1, client);
            SendMessage(surface.Handle, 0x0203, (IntPtr)1, client);
            Application.DoEvents();
            if (toggles != 0)
                throw new InvalidOperationException("double-click on the covered client must not toggle scale");

            SendMessage(form.Handle, PreviewForm.WmNcLButtonDblClk, (IntPtr)PreviewForm.HtCaption, IntPtr.Zero);
            Application.DoEvents();
            if (toggles != 1 || HostSettings.PreviewScale != HostSettings.ScalePixel)
                throw new InvalidOperationException("caption double-click did not switch to pixel");
            if (IsZoomed(form.Handle) || form.WindowState == FormWindowState.Maximized)
                throw new InvalidOperationException("caption double-click maximized the preview instead of toggling scale");

            if (!form.TryProcessToggleKey(Keys.F2) || toggles != 2 || HostSettings.PreviewScale != HostSettings.ScaleFit)
                throw new InvalidOperationException("F2 did not toggle the preview scale");
            if (form.TryProcessToggleKey(Keys.F3))
                throw new InvalidOperationException("unrelated keys must not toggle the preview scale");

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
            Console.WriteLine("preview scale toggle ok");
            return 0;
        }
    }
#endif
}
