// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;

// A frame whose menu bindings only exist while the corresponding header is open.
internal static class WindowsLazyMenu
{
    [STAThread]
    static void Main(string[] args)
    {
        var panel = new DockPanel();
        var bar = new Menu();
        DockPanel.SetDock(bar, Dock.Top);
        panel.Children.Add(bar);
        var editor = new TextBox();
        panel.Children.Add(editor);
        var window = new Window { Content = panel, Title = args[1], Width = 480, Height = 260 };
        var log = Path.Combine(args[0], "events.txt");
        Action<string> record = line => File.AppendAllText(log, line + "\n");
        Action<string, string, Key, ModifierKeys> add = (name, chord, key, modifiers) => {
            var header = new MenuItem { Header = name };
            var command = new RoutedCommand();
            window.CommandBindings.Add(new CommandBinding(command, (s, e) => record("execute " + chord)));
            window.InputBindings.Add(new KeyBinding(command, key, modifiers));
            header.Items.Add(new MenuItem { Header = "Other", IsEnabled = false });
            header.SubmenuOpened += (s, e) => {
                record("open " + name);
                var item = new MenuItem { Header = "Run", Command = command, CommandTarget = window };
                AutomationProperties.SetAcceleratorKey(item, chord);
                header.Items.Add(item);
                // Two distinct providers advertising the same chord must
                // not be mistaken for a duplicated view of a single peer.
                for (int i = 0; i < 2; i++)
                {
                    var conflict = new MenuItem { Header = "Duplicate" };
                    AutomationProperties.SetAcceleratorKey(conflict, "Ctrl+J");
                    conflict.Click += (sender, args_) => record("execute wrong command");
                    header.Items.Add(conflict);
                }
            };
            header.SubmenuClosed += (s, e) => {
                record("close " + name);
                while (header.Items.Count > 1) header.Items.RemoveAt(1);
            };
            bar.Items.Add(header);
        };
        add("Workspace", "Ctrl+S", Key.S, ModifierKeys.Control);
        add("Tools", "Ctrl+Shift+K", Key.K, ModifierKeys.Control | ModifierKeys.Shift);
        window.ContentRendered += (s, e) => { editor.Focus(); record("ready"); };
        new Application().Run(window);
    }
}
