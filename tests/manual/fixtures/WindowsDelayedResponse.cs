// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Diagnostics;
using System.IO;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Threading;

// An independent log distinguishes missed observations from lost or repeated input.
internal static class WindowsDelayedResponse
{
    [STAThread]
    private static void Main(string[] args)
    {
        RenderOptions.ProcessRenderMode = RenderMode.SoftwareOnly;
        var app = new Application();
        var panel = new StackPanel { Margin = new Thickness(10) };
        var host = new Window { Title = args[1], Left = 90, Top = 88, Width = 420, Height = 306, Content = panel };
        var open = new Button {
            Content = "Open response", Background = new SolidColorBrush(Color.FromRgb(226, 113, 27)),
            Height = 45, Margin = new Thickness(6)
        };
        var clear = new Button { Content = "Reset form", Height = 38, Margin = new Thickness(6) };
        var label = new TextBlock { Text = "Initial page", FontSize = 20, Margin = new Thickness(8) };
        var box = new Border { Background = Brushes.White, Child = label, Height = 68 };
        AutomationProperties.SetAutomationId(open, "PopupStart");
        AutomationProperties.SetAutomationId(clear, "FormReset");
        panel.Children.Add(open);
        panel.Children.Add(clear);
        panel.Children.Add(box);

        int opens = 0, resets = 0, shows = 0;
        long elapsed = 0;
        Window popup = null;
        var serializer = new JavaScriptSerializer();
        var watch = new Stopwatch();
        var path = Path.Combine(args[0], "state");
        Action save = () => File.WriteAllText(path, serializer.Serialize(new {
            hwnd = new WindowInteropHelper(host).Handle.ToInt64(), opens, resets, shows, elapsed,
            owned = popup != null
        }));
        var fill = new SolidColorBrush(Color.FromRgb(238, 0, 228));
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(420) };
        timer.Tick += (sender, e) => {
            timer.Stop();
            if (args[2] == "owned")
            {
                popup = new Window {
                    Title = "Delayed panel", Owner = host, Left = 156, Top = 175, Width = 290, Height = 118,
                    Content = new TextBlock { Text = "LATE RESPONSE", FontSize = 21, Margin = new Thickness(14) },
                    Background = fill, ShowActivated = false, ShowInTaskbar = false
                };
                popup.Show();
            }
            else if (args[2] == "inline")
            {
                label.Text = "LATE RESPONSE";
                box.Background = fill;
            }
            elapsed = watch.ElapsedMilliseconds;
            shows++;
            save();
        };
        Action start = () => {
            opens++;
            watch.Restart();
            timer.Start();
            save();
        };
        open.Click += (sender, e) => start();
        host.PreviewKeyDown += (sender, e) => {
            if (e.Key == Key.F5)
            {
                e.Handled = true;
                start();
            }
        };
        clear.Click += (sender, e) => {
            resets++;
            timer.Stop();
            if (popup != null)
            {
                popup.Close();
                popup = null;
            }
            label.Text = "Initial page";
            box.Background = Brushes.White;
            save();
        };
        host.ContentRendered += (sender, e) => save();
        app.Run(host);
    }
}
