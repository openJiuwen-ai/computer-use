// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Web.Script.Serialization;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;
using System.Threading;

internal static class WindowsElementScrollProbe
{
    [DllImport("user32.dll")] static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] static extern int GetMessageTime();
    [DllImport("user32.dll")] static extern bool GetCursorPos(out XY point);
    [DllImport("user32.dll")] static extern bool SystemParametersInfo(uint action, uint parameter, out uint value, uint flags);
    [StructLayout(LayoutKind.Sequential)] struct XY { public int X, Y; }

    static readonly List<object> events = new List<object>();
    static void Record(string receiver, string kind, int x = 0, int y = 0)
    {
        if (events.Count < 400)
            events.Add(new { receiver, kind, x, y, qpc = Stopwatch.GetTimestamp(), messageMs = GetMessageTime() });
    }

    static void ObserveWindow(Window window, string name)
    {
        window.MouseEnter += (_, e) => Record(name, "wpfEnter");
        window.MouseLeave += (_, e) => Record(name, "wpfLeave");
        window.PreviewMouseMove += (_, e) => Record(name, "wpfMove");
        window.PreviewMouseWheel += (_, e) => Record(name, "wpfWheel");
        window.SourceInitialized += (_, e) => ((HwndSource)PresentationSource.FromVisual(window)).AddHook(
            delegate(IntPtr hwnd, int message, IntPtr w, IntPtr l, ref bool handled)
            {
                string kind = message == 0 ? "WM_NULL" : message == 0x200 ? "WM_MOUSEMOVE" : message == 0x20A ? "WM_MOUSEWHEEL" :
                    message == 0x20E ? "WM_MOUSEHWHEEL" : message == 0x2A3 ? "WM_MOUSELEAVE" : null;
                if (kind != null) Record(name, kind, (short)(l.ToInt64() & 0xFFFF), (short)(l.ToInt64() >> 16));
                return IntPtr.Zero;
            });
    }

    [STAThread]
    static void Main(string[] args)
    {
        string folder = args[0];
        var app = new Application();
        var outer = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Visible };
        var inner = new ListBox { Height = 155 };
        AutomationProperties.SetName(outer, "Outer viewport");
        AutomationProperties.SetName(inner, "Inner viewport");
        VirtualizingStackPanel.SetIsVirtualizing(inner, false);
        var original = new ListBoxItem { Content = "Original scroll row" };
        AutomationProperties.SetName(original, "Original scroll row");
        inner.Items.Add(original);
        for (int n = 1; n < 30; n++)
            inner.Items.Add("Other row " + n);
        var panel = new StackPanel();
        panel.Children.Add(inner);
        panel.Children.Add(new Border { Height = 1300, Background = Brushes.WhiteSmoke });
        outer.Content = panel;
        var host = new DockPanel();
        var wheel = new Button { Height = 40, Background = Brushes.LightBlue };
        AutomationProperties.SetName(wheel, "Wheel-only surface");
        int wheelMessages = 0, wheelDelta = 0, windowWheel = 0, rawWheel = 0;
        string windowSource = null, rawPoint = null;
        wheel.PreviewMouseWheel += (_, e) =>
        {
            Record("button", "wpfWheel");
            wheelMessages++; wheelDelta += e.Delta; e.Handled = true;
        };
        DockPanel.SetDock(wheel, Dock.Bottom);
        host.Children.Add(wheel);
        host.Children.Add(outer);
        var window = new Window { Width = 460, Height = 340, Title = args[1], Content = host };
        ObserveWindow(window, "original");
        wheel.MouseEnter += (_, e) => Record("button", "wpfEnter");
        uint wheelRouting;
        bool routingKnown = SystemParametersInfo(0x201c, 0, out wheelRouting, 0);
        window.AddHandler(Mouse.PreviewMouseWheelEvent, new MouseWheelEventHandler((_, e) =>
        {
            windowWheel++;
            windowSource = e.OriginalSource == null ? null : e.OriginalSource.GetType().FullName;
        }), true);
        window.SourceInitialized += (_, e) => ((HwndSource)PresentationSource.FromVisual(window)).AddHook(
            delegate(IntPtr hwnd, int message, IntPtr w, IntPtr l, ref bool handled)
            {
                if (message == 0x20A || message == 0x20E)
                {
                    rawWheel++;
                    rawPoint = (short)(l.ToInt64() & 0xFFFF) + "," + (short)((l.ToInt64() >> 16) & 0xFFFF);
                }
                return IntPtr.Zero;
            });
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(80) };
        bool removed = false, positioned = false, blocked = false;
        Window auxiliary = null;
        XY initial = new XY(), placed = new XY();
        bool saved = false;
        int auxiliaryWheels = 0;
        int innerChanges = 0;
        double innerOffset = 0;
        inner.AddHandler(ScrollViewer.ScrollChangedEvent, new ScrollChangedEventHandler((_, e) =>
        {
            if (e.VerticalChange != 0) innerChanges++;
            innerOffset = e.VerticalOffset;
        }));
        timer.Tick += (_, e) =>
        {
            if (File.Exists(Path.Combine(folder, "stop")))
            {
                // The fixture alone owns the initial hover and the optional
                // Computer.scroll movement. Don't undo later user movement.
                XY last;
                if (positioned && saved && GetCursorPos(out last))
                {
                    var destination = wheel.PointToScreen(new Point(wheel.ActualWidth / 2, wheel.ActualHeight / 2));
                    if (last.Equals(placed) || (File.Exists(Path.Combine(folder, "global-wheel")) &&
                        last.X == (int)destination.X && last.Y == (int)destination.Y))
                        SetCursorPos(initial.X, initial.Y);
                }
                app.Shutdown();
                return;
            }
            if (!removed && File.Exists(Path.Combine(folder, "remove")))
            {
                inner.Items.Remove(original);
                removed = true;
            }
            if (File.Exists(Path.Combine(folder, "focus-wheel")) && !positioned)
            {
                // Fix the initial hover on a different viewport in this same HWND.
                // A wheel delivered before the move takes effect must be observable on that viewport.
                FrameworkElement start = File.Exists(Path.Combine(folder, "start-on-target")) ? (FrameworkElement)wheel : inner;
                if (File.Exists(Path.Combine(folder, "start-outside")))
                {
                    if (auxiliary == null)
                    {
                        var work = SystemParameters.WorkArea;
                        auxiliary = new Window { Width = 110, Height = 100, ShowActivated = false,
                            ShowInTaskbar = false, Owner = window, Title = "Scroll starting point", Top = window.Top,
                            Left = window.Left - 125 >= work.Left ? window.Left - 125 : window.Left + window.Width + 5,
                            WindowStartupLocation = WindowStartupLocation.Manual, Content = new Border { Background = Brushes.PeachPuff } };
                        auxiliary.PreviewMouseWheel += (sender, evt) => { auxiliaryWheels++; };
                        ObserveWindow(auxiliary, "auxiliary");
                        auxiliary.Show();
                        auxiliary.UpdateLayout();
                    }
                    start = auxiliary;
                }
                var point = start.PointToScreen(new Point(start.ActualWidth / 2, start.ActualHeight / 2));
                saved = GetCursorPos(out initial);
                placed = new XY { X = (int)point.X, Y = (int)point.Y };
                positioned = saved && SetCursorPos(placed.X, placed.Y);
                wheel.Focus();
            }
            var center = wheel.PointToScreen(new Point(wheel.ActualWidth / 2, wheel.ActualHeight / 2));
            var busyFile = Path.Combine(folder, "busy-ms");
            if (!blocked && File.Exists(busyFile))
            {
                // Pin the same physical input to a slow GUI turn. The separate Python process can
                // call the public SDK while this GUI thread cannot dequeue mouse messages.
                blocked = true;
                int busyMs = Int32.Parse(File.ReadAllText(busyFile));
                Record("dispatcher", "blocked");
                File.WriteAllText(Path.Combine(folder, "gui-blocked"), "");
                var until = Stopwatch.StartNew();
                XY cursor;
                while (until.ElapsedMilliseconds < 5000)
                {
                    if (GetCursorPos(out cursor) && cursor.X == (int)center.X && cursor.Y == (int)center.Y)
                    {
                        Record("dispatcher", "systemCursorAtTarget");
                        File.WriteAllText(Path.Combine(folder, "cursor-at-target"), "");
                        break;
                    }
                    Thread.Sleep(1);
                }
                Thread.Sleep(busyMs);
                Record("dispatcher", "released");
            }
            var state = new { settled = File.Exists(Path.Combine(folder, "settle")), targetX = (int)center.X, targetY = (int)center.Y, inner = innerOffset, outer = outer.VerticalOffset, innerChanges, removed,
                              events, qpcFrequency = Stopwatch.Frequency, wheelRouting = routingKnown ? (int)wheelRouting : -1,
                              wheelMessages, wheelDelta, wheelFocused = wheel.IsKeyboardFocused, rawWheel, rawPoint,
                              wheelOrigin = wheel.PointToScreen(new Point(0, 0)).ToString(),
                              wheelWidth = wheel.ActualWidth, wheelHeight = wheel.ActualHeight,
                              over = wheel.IsMouseOver, startOverList = inner.IsMouseOver, startOutside = auxiliary != null && auxiliary.IsMouseOver,
                              auxiliaryWheels, windowWheel, windowSource };
            var path = Path.Combine(folder, "state.json");
            File.WriteAllText(path + ".tmp", new JavaScriptSerializer().Serialize(state));
            if (File.Exists(path)) File.Replace(path + ".tmp", path, null);
            else File.Move(path + ".tmp", path);
        };
        window.Loaded += (_, e) => timer.Start();
        app.Run(window);
    }
}
