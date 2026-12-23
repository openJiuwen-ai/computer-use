// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

// Diagnostic fixture only: records actual delivered WinForms mouse events.
// No native SDK stubs or synthetic success state are used by this window.
internal sealed class HeldDragForms : Form
{
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    readonly string folder;
    readonly Stopwatch clock = Stopwatch.StartNew();
    Point current = new Point(60, 100);
    HeldDragForms(string title, string folder)
    {
        this.folder = folder;
        Text = title;
        ClientSize = new Size(600, 220);
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.White;
        DoubleBuffered = true;
        MouseWheel += (sender, e) => Record("wheel-" + e.Delta, e);
        MouseDown += (sender, e) => { Capture = true; Record("down", e); };
        MouseMove += (sender, e) =>
        {
            if (e.Button == MouseButtons.Left) { current = e.Location; Record("move", e); Invalidate(); }
        };
        MouseUp += (sender, e) => { Record("up", e); Capture = false; };
        Shown += (sender, e) =>
        {
            Activate();
            var start = PointToScreen(new Point(60, 100));
            var middle = PointToScreen(new Point(250, 100));
            var end = PointToScreen(new Point(420, 100));
            File.WriteAllText(Path.Combine(folder, "ready.json"), "{\"hwnd\":" + Handle.ToInt64() +
                ",\"start\":[" + start.X + "," + start.Y + "],\"middle\":[" + middle.X + "," + middle.Y +
                "],\"end\":[" + end.X + "," + end.Y + "]}");
        };
    }
    void Record(string kind, MouseEventArgs e)
    {
        File.AppendAllText(Path.Combine(folder, "events.jsonl"), "{\"kind\":\"" + kind +
            "\",\"milliseconds\":" + clock.ElapsedMilliseconds + ",\"x\":" + e.X + ",\"y\":" + e.Y + "}\n");
    }
    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        e.Graphics.DrawString("CUA held drag diagnostic: actual window event log", Font, Brushes.Black, 16, 18);
        e.Graphics.DrawRectangle(Pens.DarkGreen, 400, 80, 40, 40);
        e.Graphics.FillEllipse(Brushes.DodgerBlue, current.X - 12, current.Y - 12, 24, 24);
    }
    [STAThread] static void Main(string[] args)
    {
        SetProcessDpiAwarenessContext(new IntPtr(-4));
        Application.EnableVisualStyles();
        Application.Run(new HeldDragForms(args[0], args[1]));
    }
}
