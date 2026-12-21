// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Threading;
using System.Web.Script.Serialization;

internal static class WindowsClickRecoveryProbe
{
    [STAThread]
    static void Main(string[] args)
    {
        var folder = args[0];
        var window = new Window { Title = args[1], Left = 150, Top = 120, Width = 480, Height = 260 };
        var checkbox = new CheckBox { Content = "Change selection", Width = 200, Height = 44 };
        AutomationProperties.SetName(checkbox, "Original checkbox");
        window.Content = checkbox;

        int checks = 0, coverInputs = 0;
        int[] clickPosition = null;
        window.PreviewMouseDown += (s, e) => {
            var point = window.PointToScreen(e.GetPosition(window));
            clickPosition = new[] { (int)Math.Round(point.X), (int)Math.Round(point.Y) };
        };
        checkbox.Checked += delegate { checks++; };
        checkbox.Unchecked += delegate { checks++; };
        Window cover = null;
        bool wasMinimized = false;
        window.StateChanged += delegate {
            if (window.WindowState == WindowState.Minimized) wasMinimized = true;
            else if (wasMinimized && File.Exists(Path.Combine(folder, "resize-on-restore")))
            {
                window.Width += 140;
                wasMinimized = false;
            }
        };
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(75) };
        var json = new JavaScriptSerializer();
        var app = new Application { ShutdownMode = ShutdownMode.OnMainWindowClose };
        timer.Tick += delegate
        {
            if (File.Exists(Path.Combine(folder, "stop"))) { app.Shutdown(); return; }
            if (cover == null && File.Exists(Path.Combine(folder, "cover")))
            {
                cover = new Window { Title = args[1] + " obstruction", Left = window.Left, Top = window.Top,
                    Width = window.Width, Height = window.Height, Topmost = true, ShowActivated = false };
                cover.Content = new Button { Content = "Unrelated command" };
                cover.PreviewMouseDown += delegate { coverInputs++; };
                cover.Show();
            }
            var minimize = Path.Combine(folder, "minimize");
            if (File.Exists(minimize)) { File.Delete(minimize); window.WindowState = WindowState.Minimized; }
            var snapshot = new { checks, clickPosition, coverInputs, covered = cover != null && cover.IsVisible,
                minimized = window.WindowState == WindowState.Minimized, hwnd = new WindowInteropHelper(window).Handle.ToInt64() };
            var file = Path.Combine(folder, "state.json");
            try
            {
                File.WriteAllText(file + ".next", json.Serialize(snapshot));
                if (File.Exists(file)) File.Replace(file + ".next", file, null);
                else File.Move(file + ".next", file);
            }
            catch (IOException) {}
        };
        window.Loaded += delegate { window.Activate(); timer.Start(); };
        app.Run(window);
    }
}
