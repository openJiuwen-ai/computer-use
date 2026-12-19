// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.IO;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Automation.Peers;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Documents;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Threading;

internal static class WindowsSharedWindow
{
    sealed class Document : ContentControl
    {
        protected override AutomationPeer OnCreateAutomationPeer() { return new Peer(this); }
        sealed class Peer : FrameworkElementAutomationPeer
        {
            internal Peer(Document owner) : base(owner) { }
            protected override AutomationControlType GetAutomationControlTypeCore() { return AutomationControlType.Document; }
        }
    }

    static ScrollViewer View(DependencyObject root)
    {
        if (root is ScrollViewer) return (ScrollViewer)root;
        for (int i = 0; i < VisualTreeHelper.GetChildrenCount(root); i++)
        {
            var view = View(VisualTreeHelper.GetChild(root, i));
            if (view != null) return view;
        }
        return null;
    }

    static Button Bind(Window window, Panel bar, RoutedCommand command, IInputElement target,
                       ModifierKeys modifier, Key key, string accelerator)
    {
        window.InputBindings.Add(new KeyBinding(command, key, modifier) { CommandTarget = target });
        var button = new Button { Content = command.Name, Command = command, CommandTarget = target };
        AutomationProperties.SetAcceleratorKey(button, accelerator);
        bar.Children.Add(button);
        return button;
    }

    [STAThread]
    static void Main(string[] args)
    {
        var app = new Application();
        var root = new StackPanel();
        var host = new Window { Title = args[1], Left = 90, Top = 100, Width = 540, Height = 508, Content = root };
        var other = new TextBox { Text = "unchanged" };
        var sibling = new Window { Title = args[1] + " companion", Left = 140, Top = 145, Width = 400, Height = 160,
                                   Content = other, ShowActivated = false };
        AutomationProperties.SetName(other, "Sibling editor");
        sibling.Show();
        var primary = new Button { Height = 44, Content = new Border {
            Width = 160, Height = 26, Background = new SolidColorBrush(Color.FromRgb(226, 113, 27)),
            Child = new TextBlock { Text = "Primary action", HorizontalAlignment = HorizontalAlignment.Center }
        } };
        AutomationProperties.SetName(primary, "Primary action");
        var secondary = new Button { Content = "Adjacent action", Height = 44 };
        AutomationProperties.SetAutomationId(primary, "cuaPrimary");
        AutomationProperties.SetAcceleratorKey(primary, "Ctrl+F");
        int clicks = 0, adjacent = 0, right = 0, doubleClicks = 0, submissions = 0;
        host.InputBindings.Add(new KeyBinding(ApplicationCommands.Find, Key.F, ModifierKeys.Control));
        host.CommandBindings.Add(new CommandBinding(ApplicationCommands.Find, (s, e) => clicks++));
        primary.Command = ApplicationCommands.Find;
        primary.CommandTarget = host;
        secondary.Click += (s, e) => adjacent++;
        int presses = 0, releases = 0, wheel = 0, adjacentWheel = 0, horizontal = 0;
        host.SourceInitialized += (s, e) => {
            var source = HwndSource.FromHwnd(new WindowInteropHelper(host).Handle);
            source.AddHook((IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam, ref bool handled) => {
                if (msg == 0x020e) horizontal += (short)(wParam.ToInt64() >> 16);
                return IntPtr.Zero;
            });
        };
        primary.PreviewMouseWheel += (s, e) => { wheel += e.Delta; e.Handled = true; };
        secondary.PreviewMouseWheel += (s, e) => { adjacentWheel += e.Delta; e.Handled = true; };
        // Model work done by the receiver inside the original mouse event.
        var delay = args.Length > 2 ? args[2] : "";
        primary.PreviewMouseLeftButtonDown += (s, e) => {
            presses++;
            if (delay == "wpf-slow-down") System.Threading.Thread.Sleep(210);
            if (delay == "wpf-timeout-down") System.Threading.Thread.Sleep(850);
        };
        primary.PreviewMouseLeftButtonUp += (s, e) => {
            releases++;
            if (delay == "wpf-slow-up") System.Threading.Thread.Sleep(210);
            if (delay == "wpf-timeout-up") System.Threading.Thread.Sleep(850);
        };
        primary.PreviewMouseRightButtonDown += (s, e) => right++;
        primary.MouseDoubleClick += (s, e) => doubleClicks++;
        root.Children.Add(primary);
        root.Children.Add(secondary);
        var editor = new TextBox { Height = 38 };
        var neighbor = new TextBox { Height = 38, Text = "neighbor" };
        AutomationProperties.SetName(editor, "Search field");
        AutomationProperties.SetName(neighbor, "Neighbor field");
        root.Children.Add(editor);
        root.Children.Add(neighbor);
        int neighborKeys = 0;
        // A command can edit a named field without transferring keyboard
        // focus to it. Observe the actual routed Right pair independently.
        Func<object, string> recipient = value => value == null ? null :
            value == editor ? "search" : value == neighbor ? "neighbor" :
            value == primary ? "primary" : value == secondary ? "secondary" : value.GetType().Name;
        int rightDown = 0, rightUp = 0, downMask = 0, upMask = 0;
        int tabDown = 0, tabUp = 0, tabMask = -1, tabReleaseMask = -1;
        string tabFrom = null;
        int newDown = 0, newUp = 0, redoDown = 0, redoUp = 0, saveKeys = 0;
        string downReceiver = null, upReceiver = null;
        host.AddHandler(Keyboard.PreviewKeyDownEvent, new KeyEventHandler((s, e) => {
            if (e.Key == Key.S) saveKeys++;
            if (e.Key == Key.N && e.KeyboardDevice.Modifiers == ModifierKeys.Control) newDown++;
            if (e.Key == Key.Y && e.KeyboardDevice.Modifiers == ModifierKeys.Control) redoDown++;
            if (e.Key == Key.Tab)
            {
                tabDown++;
                tabFrom = recipient(e.OriginalSource);
                tabMask = (int)e.KeyboardDevice.Modifiers;
            }
            if (e.Key != Key.Right) return;
            rightDown++;
            downReceiver = recipient(e.OriginalSource);
            downMask = (int)e.KeyboardDevice.Modifiers;
        }), true);
        host.AddHandler(Keyboard.PreviewKeyUpEvent, new KeyEventHandler((s, e) => {
            if (e.Key == Key.N && e.KeyboardDevice.Modifiers == ModifierKeys.Control) newUp++;
            if (e.Key == Key.Y && e.KeyboardDevice.Modifiers == ModifierKeys.Control) redoUp++;
            if (e.Key == Key.Tab)
            {
                tabUp++;
                tabReleaseMask = (int)e.KeyboardDevice.Modifiers;
            }
            if (e.Key != Key.Right) return;
            rightUp++;
            upReceiver = recipient(e.OriginalSource);
            upMask = (int)e.KeyboardDevice.Modifiers;
        }), true);
        neighbor.PreviewKeyDown += (s, e) => { if (e.Key == Key.Return) neighborKeys++; };
        var bar = new WrapPanel();
        int saves = 0;
        if (delay == "wpf-accelerators")
        {
            var embedded = new Button { Content = "Document action" };
            AutomationProperties.SetAcceleratorKey(embedded, "Ctrl+N");
            embedded.Click += (s, e) => adjacent++;
            bar.Children.Add(new Document { Content = embedded });
        }
        host.CommandBindings.Add(new CommandBinding(ApplicationCommands.Save, (s, e) => saves++));
        Bind(host, bar, ApplicationCommands.Save, host, ModifierKeys.Control, Key.S, "Ctrl+S");
        Bind(host, bar, ApplicationCommands.SelectAll, editor, ModifierKeys.Control, Key.A, "Ctrl+A");
        Bind(host, bar, ApplicationCommands.Undo, editor, ModifierKeys.Control, Key.Z, "Ctrl+Z");
        var redo = Bind(host, bar, ApplicationCommands.Redo, editor, ModifierKeys.Control, Key.Y, "Ctrl+Y");
        Bind(host, bar, EditingCommands.MoveLeftByWord, editor, ModifierKeys.Control, Key.Left, "Ctrl+Left");
        Bind(host, bar, EditingCommands.SelectRightByCharacter, editor, ModifierKeys.Shift, Key.Right, "Shift+Right");
        root.Children.Add(bar);
        // WPF's idle command manager doesn't see a hardware key here.
        // The application exposes live command availability to automation.
        editor.TextChanged += (s, e) => CommandManager.InvalidateRequerySuggested();
        editor.PreviewKeyDown += (s, e) => { if (e.Key == Key.Return) submissions++; };
        var outer = new ScrollViewer { Height = 174, VerticalScrollBarVisibility = ScrollBarVisibility.Visible };
        var inner = new ListBox { Height = 155 };
        AutomationProperties.SetName(outer, "Outer viewport");
        AutomationProperties.SetName(inner, "Inner viewport");
        for (int i = 0; i < 80; i++) inner.Items.Add("List row " + i);
        var content = new StackPanel();
        content.Children.Add(inner);
        content.Children.Add(new Border { Height = 1200, Background = Brushes.WhiteSmoke });
        outer.Content = content;
        root.Children.Add(outer);
        // Two unrelated controls overlap in the same presentation source.
        var overlay = new Grid { Height = 42 };
        var lower = new Button { Content = "Covered action" };
        var upper = new Button { Content = "Covering action" };
        lower.Click += (s, e) => adjacent++;
        upper.Click += (s, e) => adjacent++;
        AutomationProperties.SetAutomationId(lower, "cuaCovered");
        overlay.Children.Add(lower);
        overlay.Children.Add(upper);
        root.Children.Add(overlay);
        var report = Path.Combine(args[0], "state");
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(40) };
        var serializer = new JavaScriptSerializer();
        host.ContentRendered += (s, e) => {
            editor.Text = "one";
            editor.Select(3, 0);
            editor.SelectedText = " two";
            editor.Select(7, 0);
            neighbor.Focus();
            neighbor.Select(neighbor.Text.Length, 0);
            timer.Start();
        };
        timer.Tick += (s, e) => {
            var view = View(inner);
            if (view == null) return;
            var point = secondary.PointToScreen(new Point(secondary.ActualWidth / 2, secondary.ActualHeight / 2));
            var json = serializer.Serialize(new {
                hwnd = new WindowInteropHelper(host).Handle.ToInt64(),
                sibling = new WindowInteropHelper(sibling).Handle.ToInt64(),
                clicks, adjacent, right, doubleClicks, submissions, neighborKeys, presses, releases, wheel, adjacentWheel, saves, saveKeys, text = editor.Text, neighbor = neighbor.Text,
                nextButton = new[] { (int)point.X, (int)point.Y }, captured = Mouse.Captured != null,
                selection = new[] { editor.SelectionStart, editor.SelectionLength }, editor.CanUndo, editor.CanRedo, redoEnabled = redo.IsEnabled,
                neighborSelection = new[] { neighbor.SelectionStart, neighbor.SelectionLength },
                recipient = recipient(Keyboard.FocusedElement), rightDown, rightUp, downMask, upMask,
                tabDown, tabUp, tabMask, tabReleaseMask, tabFrom,
                downReceiver, upReceiver, newDown, newUp, redoDown, redoUp, horizontal,
                siblingText = other.Text, inner = view.VerticalOffset, outer = outer.VerticalOffset,
                searchFocus = editor.IsFocused, keyboardFocus = editor.IsKeyboardFocused
            });
            try { File.WriteAllText(report, json); } catch (IOException) { }
        };
        app.Run(host);
    }
}
