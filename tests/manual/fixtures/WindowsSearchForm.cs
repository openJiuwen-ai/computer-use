// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
using System;
using System.Drawing;
using System.IO;
using System.Web.Script.Serialization;
using System.Windows.Forms;

internal static class WindowsSearchForm
{
    [STAThread]
    static void Main(string[] args)
    {
        var host = new Form { Text = args[1], StartPosition = FormStartPosition.Manual,
                              Location = new Point(120, 110), ClientSize = new Size(420, 165) };
        var neighbor = new TextBox { Text = "neighbor", AccessibleName = "Neighbor field",
                                     Bounds = new Rectangle(30, 24, 340, 32) };
        var search = new TextBox { AccessibleName = "Search field", BackColor = Color.DodgerBlue,
                                   Bounds = new Rectangle(30, 84, 340, 32) };
        host.Controls.AddRange(new Control[] { neighbor, search });
        int submitted = 0, changes = 0;
        string last = "";
        search.TextChanged += (s, e) => { if (search.Text.Length != 0) changes++; };
        search.KeyDown += (s, e) => {
            if (e.KeyCode != Keys.Return) return;
            e.SuppressKeyPress = true;
            submitted++;
            last = search.Text;
            search.Clear();
        };
        var timer = new Timer { Interval = 25 };
        var serializer = new JavaScriptSerializer();
        timer.Tick += (s, e) => {
            if (args.Length == 3 && args[2] == "event-probe")
            {
                string next = Path.Combine(args[0], "next.txt");
                if (File.Exists(next))
                {
                    search.Text = File.ReadAllText(next);
                    File.Delete(next);
                }
            }
            var state = serializer.Serialize(new {
                hwnd = host.Handle.ToInt64(), text = search.Text, neighbor = neighbor.Text,
                submitted, changes, lastText = last, selected = host.ActiveControl == search ? "search" : "other"
            });
            try { File.WriteAllText(Path.Combine(args[0], "search.json"), state); } catch (IOException) { }
        };
        host.Shown += (s, e) => { neighbor.Focus(); timer.Start(); };
        Application.Run(host);
    }
}
