// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Threading;
using System.Web.Script.Serialization;

internal static class IntentOverlapProbe
{
    [STAThread]
    static void Main(string[] args)
    {
        string output = args[0];
        bool covered = args[2] == "covered";
        var window = new Window { Title = args[1], Width = 420, Height = 180,
                                  WindowStartupLocation = WindowStartupLocation.CenterScreen };
        var panel = new Canvas();
        var original = new Button { Content = "Original", Width = 240, Height = 72 };
        var cover = new Button { Content = "Cover", Width = covered ? 240 : 150, Height = 72 };
        AutomationProperties.SetName(original, "Original");
        AutomationProperties.SetName(cover, "Cover");
        foreach (var button in new[] { original, cover })
        {
            Canvas.SetTop(button, 22);
            Canvas.SetLeft(button, button == original || covered ? 20 : 110);
            panel.Children.Add(button);
        }
        int originalCount = 0, coverCount = 0;
        original.Click += delegate { originalCount++; };
        cover.Click += delegate { coverCount++; };
        window.Content = panel;
        var app = new Application();
        var end = DateTime.UtcNow.AddMinutes(2);
        var json = new JavaScriptSerializer();
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(40) };
        timer.Tick += delegate {
            if (File.Exists(Path.Combine(output, "stop")) || DateTime.UtcNow >= end) { app.Shutdown(); return; }
            var source = PresentationSource.FromVisual(original) as HwndSource;
            var other = PresentationSource.FromVisual(cover) as HwndSource;
            var hit = original.TranslatePoint(new Point(original.ActualWidth / 2, original.ActualHeight / 2), panel);
            var local = cover.TranslatePoint(new Point(0, 0), panel);
            var coverRect = new Rect(local, new Size(cover.ActualWidth, cover.ActualHeight));
            var state = new { originalCount, coverCount, sharedWindow = source != null && other != null &&
                source.Handle == other.Handle, centerCovered = coverRect.Contains(hit) };
            string file = Path.Combine(output, "state.json");
            File.WriteAllText(file + ".new", json.Serialize(state));
            try
            {
                if (File.Exists(file)) File.Replace(file + ".new", file, null);
                else File.Move(file + ".new", file);
            }
            catch (IOException) { /* A reader can pin the old file until the next tick. */ }
        };
        window.Loaded += delegate { window.Activate(); timer.Start(); };
        app.Run(window);
    }
}
