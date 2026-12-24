// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// Win32 drop-downs whose observable result is what a person sees after picking an item:
// the owner received the commit and the list is closed. In the common Save dialog the
// pick must not also press the dialog's default button.
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

static class ComboCommitFixture
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr FindWindow(string cls, string title);
    [DllImport("user32.dll")]
    static extern bool EnumChildWindows(IntPtr parent, EnumProc visit, IntPtr arg);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int GetClassName(IntPtr h, StringBuilder name, int length);
    [DllImport("user32.dll")]
    static extern IntPtr SendMessage(IntPtr h, int message, IntPtr w, IntPtr l);
    delegate bool EnumProc(IntPtr h, IntPtr arg);

    [STAThread]
    static void Main(string[] args)
    {
        if (args.Length > 2 && args[2] == "dialog")
            Dialog(args[0], args[1]);
        else
            Form(args[0], args[1]);
    }

    static void Form(string state, string title)
    {
        var form = new Form { Text = title, Width = 420, Height = 200, StartPosition = FormStartPosition.CenterScreen };
        var combo = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Left = 20, Top = 20, Width = 260 };
        combo.Items.AddRange(new object[] { "Text Documents (*.txt)", "All Files (*.*)", "Batch Files (*.bat)" });
        combo.SelectedIndex = 0;
        combo.AccessibleName = "Save as type";
        form.Controls.Add(combo);
        int commits = 0;
        Action write = () => File.WriteAllText(state, string.Format(
            "{{\"selected\": \"{0}\", \"commits\": {1}, \"dropped\": {2}}}",
            combo.SelectedItem, commits, combo.DroppedDown ? "true" : "false"));
        combo.SelectionChangeCommitted += (s, e) => { commits++; write(); };
        var timer = new Timer { Interval = 100 };
        timer.Tick += (s, e) => write();
        timer.Start();
        write();
        Application.Run(form);
    }

    static void Dialog(string state, string title)
    {
        bool saved = false;
        var dialog = new SaveFileDialog { Title = title, Filter = "Plain Text|*.txt|All Files|*.*|No Extension|*.", FileName = "fixture" };
        dialog.FileOk += (s, e) => { saved = true; e.Cancel = true; };
        var timer = new Timer { Interval = 100 };
        timer.Tick += (s, e) => {
            int selected = -1, dropped = 0;
            var window = FindWindow(null, title);
            EnumChildWindows(window, (h, unused) => {
                var name = new StringBuilder(64);
                GetClassName(h, name, 64);
                if (name.ToString() == "ComboBox" && (int)SendMessage(h, 0x146, IntPtr.Zero, IntPtr.Zero) == 3)
                {
                    selected = (int)SendMessage(h, 0x147, IntPtr.Zero, IntPtr.Zero);
                    dropped = (int)SendMessage(h, 0x157, IntPtr.Zero, IntPtr.Zero);
                }
                return true;
            }, IntPtr.Zero);
            File.WriteAllText(state, string.Format("{{\"open\": {0}, \"saved\": {1}, \"selected\": {2}, \"dropped\": {3}}}",
                window != IntPtr.Zero ? "true" : "false", saved ? "true" : "false", selected, dropped != 0 ? "true" : "false"));
        };
        timer.Start();
        dialog.ShowDialog();
    }
}
