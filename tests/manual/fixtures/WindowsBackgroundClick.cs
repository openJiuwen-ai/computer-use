// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
using System;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

internal sealed class WindowsBackgroundClick : Form
{
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr mode);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern short GetKeyState(int key);
    readonly string folder;
    Action onRelease;

    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern uint RegisterClipboardFormat(string name);
    [DllImport("user32.dll")] static extern IntPtr SetClipboardData(uint format, IntPtr data);
    [DllImport("kernel32.dll")] static extern IntPtr GlobalAlloc(uint flags, UIntPtr bytes);
    [DllImport("kernel32.dll")] static extern IntPtr GlobalLock(IntPtr data);
    [DllImport("kernel32.dll")] static extern bool GlobalUnlock(IntPtr data);
    [DllImport("kernel32.dll")] static extern IntPtr GlobalFree(IntPtr data);

    protected override void WndProc(ref Message message)
    {
        if ((message.Msg == 0x100 || message.Msg == 0x101) && message.WParam.ToInt32() == 'N' &&
            GetKeyState(17) < 0 && folder != null)
            File.AppendAllText(Path.Combine(folder, "window-chord"), message.Msg + Environment.NewLine);
        if (message.Msg == 0x305 && folder != null) // WM_RENDERFORMAT
        {
            var format = RegisterClipboardFormat("CUA.Test.Delayed");
            if ((uint)message.WParam.ToInt64() == format)
            {
                string path = Path.Combine(folder, "rendered");
                File.AppendAllText(path, "render" + Environment.NewLine);
                if (!File.Exists(Path.Combine(folder, "unavailable")))
                {
                    byte[] payload = System.Text.Encoding.UTF8.GetBytes("delayed " + new DirectoryInfo(folder).Name);
                    var memory = GlobalAlloc(2, new UIntPtr((uint)payload.Length));
                    var pointer = GlobalLock(memory);
                    Marshal.Copy(payload, 0, pointer, payload.Length);
                    GlobalUnlock(memory);
                    if (SetClipboardData(format, memory) == IntPtr.Zero) GlobalFree(memory);
                }
                message.Result = IntPtr.Zero;
                return;
            }
        }
        base.WndProc(ref message);
    }

    void Record(string name)
    {
        var cursor = Cursor.Position;
        File.AppendAllText(Path.Combine(folder, "events"), name + " " + GetForegroundWindow().ToInt64()
                           + " " + cursor.X + " " + cursor.Y + Environment.NewLine);
    }

    sealed class Pad : Control
    {
        readonly WindowsBackgroundClick owner;
        int scrollX, scrollY;
        bool dragging;
        Point thumb = new Point(90, 36);
        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            e.Graphics.FillRectangle(Brushes.White, thumb.X - 3, thumb.Y - 3, 7, 7);
            e.Graphics.DrawString(scrollX + "," + scrollY, Font, Brushes.White, 2, 2);
        }
        internal Pad(WindowsBackgroundClick owner)
        {
            this.owner = owner;
            Bounds = new Rectangle(50, 80, 180, 72);
            BackColor = Color.DodgerBlue;
            AccessibleName = "Blue pad";
        }
        protected override void WndProc(ref Message m)
        {
            var point = new Point((short)m.LParam.ToInt64(), (short)(m.LParam.ToInt64() >> 16));
            if (m.Msg == 0x20a || m.Msg == 0x20e)
            {
                if (!ClientRectangle.Contains(PointToClient(point))) throw new Exception("wheel position was not screen-relative");
                int delta = (short)(m.WParam.ToInt64() >> 16);
                if (m.Msg == 0x20a) scrollY -= delta;
                else scrollX += delta;
                owner.Record("offset-" + scrollX + "-" + scrollY);
                Invalidate();
                m.Result = IntPtr.Zero;
                return;
            }
            if (m.Msg == 0x201) dragging = true;
            if (m.Msg == 0x200 && dragging && ((int)m.WParam & 1) != 0)
            {
                thumb = point;
                Invalidate();
                m.Result = IntPtr.Zero;
                return;
            }
            if (m.Msg == 0x202)
            {
                if (dragging)
                    File.AppendAllText(Path.Combine(owner.folder, "drops"), thumb.X + " " + thumb.Y +
                                       " " + point.X + " " + point.Y + Environment.NewLine);
                dragging = false;
                if (owner.onRelease != null) owner.onRelease();
            }
            if (m.Msg >= 0x201 && m.Msg <= 0x209)
            {
                owner.Record("pad-" + m.Msg.ToString("x"));
                m.Result = IntPtr.Zero;
                return;
            }
            base.WndProc(ref m);
        }
    }

    sealed class Editor : TextBox
    {
        internal string Folder;
        [DllImport("user32.dll")] static extern bool ReplyMessage(IntPtr result);
        protected override void WndProc(ref Message message)
        {
            if ((message.Msg == 0x100 || message.Msg == 0x101 || message.Msg == 0x104 || message.Msg == 0x105) &&
                File.Exists(Path.Combine(Folder, "watch-chord")))
            {
                int key = message.WParam.ToInt32();
                int mask = (GetKeyState(16) < 0 ? 1 : 0) | (GetKeyState(17) < 0 ? 2 : 0) |
                           (GetKeyState(18) < 0 ? 4 : 0) | (GetKeyState(91) < 0 ? 8 : 0);
                File.AppendAllText(Path.Combine(Folder, "chords"),
                    String.Join(" ", Handle, message.Msg, key, mask, GetKeyState(key) < 0 ? 1 : 0,
                                (message.LParam.ToInt64() >> 29) & 1) + Environment.NewLine);
            }
            if (message.Msg == 0x302 && File.Exists(Path.Combine(Folder, "early-reply")))
            {
                if (ReplyMessage(IntPtr.Zero)) File.WriteAllText(Path.Combine(Folder, "replied"), "yes");
                System.Threading.Thread.Sleep(65);
            }
            base.WndProc(ref message);
            if (message.Msg == 0x302 && File.Exists(Path.Combine(Folder, "concurrent")))
                Clipboard.SetText("Concurrent copy " + new DirectoryInfo(Folder).Name);
        }
    }

    WindowsBackgroundClick(string folder, string title, bool foreground, bool keyboard)
    {
        this.folder = folder;
        Text = title;
        ClientSize = new Size(430, 332);
        StartPosition = FormStartPosition.Manual;
        var work = Screen.PrimaryScreen.WorkingArea;
        int left = Cursor.Position.X < work.Left + work.Width / 2 ? work.Right - 500 : work.Left + 30;
        Location = new Point(Math.Max(work.Left, left), work.Top + 80);
        var editor = new TextBox { Multiline = true, Dock = DockStyle.Fill };
        var current = new Editor { Folder = folder, AccessibleName = "Current editor", Text = "abcXYZ",
                                    Bounds = new Rectangle(24, 165, 155, 30) };
        var other = new Editor { Folder = folder, AccessibleName = "Addressed editor", Text = "other",
                                  Bounds = new Rectangle(208, 165, 170, 30) };
        var multi = new TextBox { Multiline = true, AccessibleName = "Multiline box",
            Bounds = new Rectangle(24, 204, 155, 75) };
        var rich = new RichTextBox { AccessibleName = "Rich editor", Bounds = new Rectangle(208, 204, 180, 75) };
        var combo = new ComboBox { Name = "cuaChoice", AccessibleName = "Editable choice", DropDownStyle = ComboBoxStyle.DropDown,
            Bounds = new Rectangle(24, 290, 172, 28) };
        Control marker;
        if (foreground)
        {
            Controls.Add(editor);
            EventHandler lost = (s, e) => {
                if (File.Exists(Path.Combine(folder, "watch-focus")))
                    File.AppendAllText(Path.Combine(folder, "lost-focus"), ((Control)s).Handle + Environment.NewLine);
            };
            editor.LostFocus += lost;
            Deactivate += lost;
            marker = editor;
        }
        else
        {
            var checkbox = new CheckBox { Text = "Original checkbox", AccessibleName = "Original checkbox",
                                          Bounds = new Rectangle(50, 23, 200, 42), BackColor = Color.Gold, UseVisualStyleBackColor = false };
            checkbox.Click += (s, e) => Record("checkbox-click");
            checkbox.CheckedChanged += (s, e) => Record("toggle-" + checkbox.Checked);
            Controls.Add(checkbox);
            marker = new Pad(this);
            Controls.Add(marker);
            Controls.Add(new Panel { AccessibleName = "Drop pad", Bounds = new Rectangle(300, 80, 80, 72),
                                     BackColor = Color.OrangeRed });
            if (keyboard)
            {
                Controls.Add(current);
                Controls.Add(other);
                Controls.Add(multi);
                Controls.Add(rich);
                Controls.Add(combo);
                // A custom drawing surface consumes WM_CHAR. The MSAA
                // text role would make the UIA proxy synthesize ValuePattern.
                var custom = new Control { AccessibleName = "Custom input", AccessibleRole = AccessibleRole.Graphic,
                                           Bounds = new Rectangle(213, 290, 155, 28) };
                custom.KeyPress += (s, e) => File.AppendAllText(Path.Combine(folder, "custom-input"), e.KeyChar.ToString());
                Controls.Add(custom);
                multi.TextChanged += (s, e) => Record("multi-change");
                combo.TextChanged += (s, e) => Record("combo-change");
                rich.TextChanged += (s, e) => Record("rich-change");
                other.KeyDown += (s, e) => { if (e.KeyCode == Keys.Return) Record("submit"); };
                KeyPressEventHandler control = (s, e) => {
                    if (e.KeyChar == 1 || e.KeyChar == 26)
                        File.AppendAllText(Path.Combine(folder, "control-chars"), (int)e.KeyChar + Environment.NewLine);
                };
                current.KeyPress += control;
                other.KeyPress += control;
                var keyLog = Path.Combine(folder, "function-key");
                current.KeyDown += (s, e) => { if (e.KeyCode == Keys.F8) File.AppendAllText(keyLog, "down" + Environment.NewLine); };
                current.KeyUp += (s, e) => { if (e.KeyCode == Keys.F8) File.AppendAllText(keyLog, "up" + Environment.NewLine); };
            }
        }
        Shown += (s, e) => {
            if (foreground) { Activate(); editor.Focus(); }
            else if (keyboard)
            {
                File.WriteAllText(Path.Combine(folder, "more-editors"),
                    multi.Handle.ToInt64() + " " + rich.Handle.ToInt64() + " " + combo.Handle.ToInt64());
                current.Focus();
                current.Select(3, 3);
                other.Select(2, 0);
                var otherPoint = other.PointToScreen(new Point(other.Width - 12, other.Height / 2));
                File.WriteAllText(Path.Combine(folder, "other-point"), otherPoint.X + " " + otherPoint.Y);
                File.WriteAllText(Path.Combine(folder, "editors"), current.Handle.ToInt64() + " " + other.Handle.ToInt64());
            }
            var point = marker.PointToScreen(new Point(marker.Width / 2, marker.Height / 2));
            File.WriteAllText(Path.Combine(folder, foreground ? "front" : "back"),
                Handle.ToInt64() + " " + marker.Handle.ToInt64() + " " + point.X + " " + point.Y);
        };
    }

    [StructLayout(LayoutKind.Sequential)]
    struct Startup
    {
        public int Size;
        public IntPtr Reserved, Desktop, Title;
        public int X, Y, Width, Height, Columns, Rows, Fill, Flags;
        public ushort Show, ReservedSize;
        public IntPtr ReservedBytes, StdIn, StdOut, StdErr;
    }
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
    static extern void GetStartupInfo(out Startup startup);

    sealed class LaunchedForm : Form
    {
        readonly bool passive;
        internal LaunchedForm()
        {
            Startup startup;
            GetStartupInfo(out startup);
            passive = (startup.Flags & 1) != 0 && startup.Show == 4;
            Text = "CUA launch " + Path.GetFileName(Application.StartupPath);
            Shown += (s, e) => File.WriteAllText(Path.Combine(Application.StartupPath, "launch-info"),
                Handle.ToInt64() + " " + startup.Flags + " " + startup.Show);
        }
        protected override bool ShowWithoutActivation { get { return passive; } }
    }

    [STAThread]
    static void Main(string[] args)
    {
        SetProcessDpiAwarenessContext(new IntPtr(-4));
        Application.EnableVisualStyles();
        if (args.Length == 0) { Application.Run(new LaunchedForm()); return; }
        var form = new WindowsBackgroundClick(args[0], args[1], args[2] == "front", args[3] == "keyboard");
        if (args.Length > 4 && (args[4] == "cover" || args[4] == "floating"))
        {
            form.TopMost = args[4] == "floating";
            form.FormBorderStyle = FormBorderStyle.None;
            form.Bounds = Screen.PrimaryScreen.WorkingArea;
        }
        if (args.Length > 4 && args[4] == "activation")
        {
            // The application itself brings another one of its windows to
            // the foreground. The SDK must not manufacture a global key or
            // mouse event to either create or undo that transition.
            var original = new WindowsBackgroundClick(args[0], "Original " + Path.GetFileName(args[0]), true, false);
            var third = new Form { Text = args[1] + " takeover" };
            original.Bounds = Screen.PrimaryScreen.WorkingArea;
            form.Shown += (s, e) => {
                original.Show();
                original.Activate();
            };
            form.onRelease = () => {
                form.Activate();
                form.Record("self-activation");
                if (File.Exists(Path.Combine(args[0], "takeover")))
                {
                    third.Show();
                    third.Activate();
                    form.Record("takeover");
                }
            };
        }
        Application.Run(form);
    }
}
