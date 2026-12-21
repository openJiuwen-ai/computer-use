// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.IO;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Threading;

// A regular WPF keyboard navigation scope. No accelerator bindings, custom
// input provider, message loop changes or test-supplied routing information.
internal static class WindowsDirectedForm
{
    static TextBox Field(string id, string seed)
    {
        var field = new TextBox {
            Text = seed, FontSize = 18, Height = 44, Margin = new Thickness(10),
            Background = new SolidColorBrush(id == "First" ? Color.FromRgb(254, 221, 193) : Colors.White)
        };
        AutomationProperties.SetName(field, id);
        AutomationProperties.SetAutomationId(field, id);
        return field;
    }

    [STAThread]
    static void Main(string[] args)
    {
        var app = new Application();
        var panel = new StackPanel();
        var host = new Window { Title = args[1], Width = 460, Height = 294, Left = 80, Top = 90,
                                ShowActivated = args[2] != "cold" };
        var neighbor = Field("Unrelated", "sibling");
        var sibling = new Window { Title = args[1] + " companion", Width = 300, Height = 138, Left = 120,
                                   Top = 110, Content = neighbor, ShowActivated = false };
        var first = Field("First", "base");
        var second = Field("Second", "adjacent");
        var submit = new Button { Content = "Commit", Height = 40, Margin = new Thickness(10) };
        AutomationProperties.SetAutomationId(submit, "SubmitForm");
        panel.Children.Add(first);
        panel.Children.Add(second);
        panel.Children.Add(submit);
        if (args[2] == "navigate-tab")
        {
            var pages = new TabControl();
            pages.Items.Add(new TabItem { Header = "Other", Content = new TextBox { Text = "other" } });
            pages.Items.Add(new TabItem { Header = "Selected", Content = panel });
            pages.SelectedIndex = 1;
            host.Content = pages;
        }
        else host.Content = panel;
        int commits = 0, downs = 0, ups = 0, tabs = 0, changesA = 0, changesB = 0;
        string savedA = null, savedB = null;
        TextBox retired = null;
        first.PreviewMouseLeftButtonDown += (s, e) => downs++;
        first.PreviewMouseLeftButtonUp += (s, e) => ups++;
        first.PreviewKeyDown += (s, e) => { if (e.Key == Key.Tab) tabs++; };
        first.TextChanged += (s, e) => changesA++;
        submit.Click += (s, e) => { savedA = first.Text; savedB = second.Text; commits++; };

        // Simulate an application replacing its editor. Both incarnations
        // use the same UIA name, AutomationId, bounds and host HWND.
        Action rebuild = () => {
            retired = second;
            panel.Children.Remove(retired);
            second = Field("Second", "new");
            second.TextChanged += (s, e) => changesB++;
            panel.Children.Insert(1, second);
            panel.UpdateLayout();
            second.Focus();
            second.Select(second.Text.Length, 0);
        };
        second.TextChanged += (s, e) => {
            changesB++;
            if (args[2] == "replace-on-edit" && retired == null) rebuild();
        };

        string state = Path.Combine(args[0], "state");
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(35) };
        var json = new JavaScriptSerializer();
        host.ContentRendered += (s, e) => {
            if (host.ShowActivated) first.Focus();
            first.Select(first.Text.Length, 0);
            timer.Start();
        };
        timer.Tick += (s, e) => {
            if (args[2] == "replace" && retired == null && File.Exists(Path.Combine(args[0], "replace")))
                rebuild();
            var value = json.Serialize(new {
                hwnd = new WindowInteropHelper(host).Handle.ToInt64(),
                sibling = new WindowInteropHelper(sibling).Handle.ToInt64(),
                a = first.Text, b = second.Text, other = neighbor.Text,
                retired = retired == null ? null : retired.Text,
                focusA = first.IsKeyboardFocused, focusB = second.IsKeyboardFocused,
                caretA = first.CaretIndex, caretB = second.CaretIndex,
                selectionA = first.SelectionLength, selectionB = second.SelectionLength,
                savedA, savedB, commits, downs, ups, tabs, changesA, changesB,
                captured = Mouse.Captured != null
            });
            try { File.WriteAllText(state, value); } catch (IOException) { }
        };
        sibling.Show();
        app.Run(host);
    }
}
