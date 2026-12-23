// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

// Owned message-aware child HWND fixture; independent of the strict global
// poster. No global input, foreground manipulation or synthetic success flag.
internal sealed class AppHeldDragForms : Form
{
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    [DllImport("user32.dll")] internal static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] internal static extern bool GetCursorPos(out Point point);
    readonly string folder;
    readonly Stopwatch clock = Stopwatch.StartNew();
    readonly Timer timer = new Timer { Interval = 40 };
    Pad pad;
    bool closed;
    int moved;
    internal AppHeldDragForms(string title, string folder)
    {
        this.folder = folder; Text = title; ClientSize = new Size(600, 270);
        StartPosition = FormStartPosition.Manual; Location = new Point(40, 80);
        pad = new Pad(this); Controls.Add(pad);
        Shown += (sender, e) =>
        {
            var sentinel = new Form { Text = "CUA foreground sentinel", Bounds = Bounds,
                StartPosition = FormStartPosition.Manual };
            sentinel.Show(); sentinel.Activate();
            timer.Tick += (s, a) =>
            {
                if (!File.Exists(Path.Combine(folder, "ready")))
                    Publish("ready", Handle);
                // File.ReadAllText denies sharing with a writer. A timer racing
                // the test's command could open a WinForms error dialog and
                // take the foreground, invalidating an otherwise healthy drag.
                if (File.Exists(Path.Combine(folder, "move-receiver-" + (moved + 1))))
                {
                    moved++;
                    pad.Left += 12; pad.Top += 7;
                    File.WriteAllText(Path.Combine(folder, "receiver-moved-" + moved), "");
                }
                if (!closed && File.Exists(Path.Combine(folder, "close-receiver")))
                {
                    closed = true; pad.Dispose();
                    pad = new Pad(this); Controls.Add(pad);
                    Publish("receiver-replaced", pad.Handle);
                }
            };
            timer.Start();
            FormClosed += (s, a) => { timer.Stop(); sentinel.Close(); };
        };
    }
    void Publish(string name, IntPtr window)
    {
        string path = Path.Combine(folder, name);
        File.WriteAllText(path + ".tmp", window.ToInt64().ToString());
        File.Move(path + ".tmp", path);
    }
    void Record(string kind, Message message, int x, int y)
    {
        Point cursor; GetCursorPos(out cursor);
        Point screen = Control.FromHandle(message.HWnd).PointToScreen(new Point(x, y));
        File.AppendAllText(Path.Combine(folder, "events.jsonl"), "{\"kind\":\"" + kind +
            "\",\"milliseconds\":" + clock.ElapsedMilliseconds + ",\"hwnd\":" + message.HWnd.ToInt64() +
            ",\"x\":" + x + ",\"y\":" + y + ",\"buttons\":" + message.WParam.ToInt64() +
            ",\"screen\":[" + screen.X + "," + screen.Y + "],\"foreground\":" + GetForegroundWindow().ToInt64() + ",\"cursor\":[" + cursor.X + "," + cursor.Y + "]}\n");
    }
    sealed class Pad : Control
    {
        readonly AppHeldDragForms owner;
        Point position = new Point(70, 110);
        bool pressed;
        internal Pad(AppHeldDragForms owner)
        {
            this.owner = owner; Bounds = new Rectangle(15, 35, 570, 220);
            BackColor = Color.White; Name = "Directed pad";
            SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, true);
        }
        protected override void WndProc(ref Message message)
        {
            if (message.Msg == 0x201 || message.Msg == 0x200 && pressed || message.Msg == 0x202)
            {
                int value = unchecked((int)message.LParam.ToInt64());
                int x = (short)(value & 65535), y = (short)((uint)value >> 16);
                string kind = message.Msg == 0x201 ? "down" : message.Msg == 0x202 ? "up" : "move";
                owner.Record(kind, message, x, y);
                if (message.Msg == 0x201) pressed = true;
                if (message.Msg == 0x200 && (message.WParam.ToInt64() & 1) != 0) { position = new Point(x, y); Invalidate(); }
                if (message.Msg == 0x202) { position = new Point(x, y); pressed = false; Invalidate(); }
                message.Result = IntPtr.Zero; return;
            }
            base.WndProc(ref message);
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.DrawString("Directed child HWND; mouse state comes from WM_* wParam", Font, Brushes.Black, 10, 10);
            e.Graphics.FillRectangle(Brushes.OrangeRed, 445, 95, 30, 30);
            e.Graphics.FillEllipse(Brushes.DodgerBlue, position.X - 10, position.Y - 10, 20, 20);
        }
    }
    [STAThread] static void Main(string[] args)
    {
        SetProcessDpiAwarenessContext(new IntPtr(-4));
        Application.EnableVisualStyles(); Application.Run(new AppHeldDragForms(args[0], args[1]));
    }
}
