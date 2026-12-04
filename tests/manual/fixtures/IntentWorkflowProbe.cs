// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;

internal static class IntentWorkflowProbe
{
    sealed class Document : Form
    {
        readonly TextBox a1 = new TextBox(), b2 = new TextBox();
        readonly List<string> events = new List<string>(), mouseDowns = new List<string>();
        readonly Form popup = new Form();

        public Document(string prefix, string name, int x)
        {
            Text = prefix + " " + name;
            StartPosition = FormStartPosition.Manual;
            Location = new Point(x, 130);
            ClientSize = new Size(380, 145);
            AddField(a1, "A1", "guard " + name, 15);
            AddField(b2, "B2", "", 190);
            ActiveControl = a1;
            AddButton(this, "Options", 15, delegate {
                events.Add("open");
                popup.Location = PointToScreen(new Point(40, 80));
                popup.Show(this);
            });
            AddButton(this, "Continue", 135, delegate { events.Add("continue"); });
            if (name == "sibling")
                AddButton(this, "Use blue", 255, delegate { events.Add("blue"); });
            popup.Text = prefix + " choices " + name;
            popup.StartPosition = FormStartPosition.Manual;
            popup.ClientSize = new Size(145, 95);
            popup.ShowInTaskbar = false;
            popup.FormBorderStyle = FormBorderStyle.FixedToolWindow;
            AddButton(popup, "Use blue", 10, delegate { events.Add("blue"); popup.Hide(); });
        }

        void AddField(TextBox field, string name, string text, int left)
        {
            field.AccessibleName = name;
            field.Text = text;
            field.SetBounds(left, 15, 150, 27);
            field.MouseDown += delegate { mouseDowns.Add(name); };
            field.TextChanged += delegate { events.Add(name + "=" + field.Text); };
            field.KeyDown += (sender, key) => {
                if (key.KeyCode != Keys.Return) return;
                events.Add("commit " + name);
                key.SuppressKeyPress = true;
            };
            Controls.Add(field);
        }

        static void AddButton(Form host, string title, int x, EventHandler clicked)
        {
            var button = new Button { Text = title, AccessibleName = title };
            button.SetBounds(x, 50, 105, 28);
            button.Click += clicked;
            host.Controls.Add(button);
        }

        internal string[] MouseDowns { get { return mouseDowns.ToArray(); } }

        internal object Record()
        {
            return new { A1 = a1.Text, B2 = b2.Text, events = events.ToArray(), open = popup.Visible };
        }
    }

    [STAThread]
    static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        var sibling = new Document(args[1], "sibling", 20);
        var target = new Document(args[1], "target", 425);
        sibling.Show();
        target.Show();
        bool matched = false, replaced = false;
        object retired = null;
        var deadline = DateTime.UtcNow.AddSeconds(150);
        var json = new JavaScriptSerializer();
        using (var timer = new Timer { Interval = 50 })
        {
            string path = Path.Combine(args[0], "state.json");
            timer.Tick += delegate {
                if (File.Exists(Path.Combine(args[0], "stop")) || DateTime.UtcNow > deadline)
                {
                    Application.Exit();
                    return;
                }
                if (!matched && File.Exists(Path.Combine(args[0], "match-titles")))
                {
                    target.Text = sibling.Text = args[1];
                    matched = true;
                }
                if (!replaced && File.Exists(Path.Combine(args[0], "replace-original")))
                {
                    retired = target.Record();
                    target.Close();
                    target = new Document(args[1], "target", 425);
                    target.Text = args[1];
                    target.Show();
                    replaced = true;
                }
                File.WriteAllText(path + ".new", json.Serialize(new { sibling = sibling.Record(), target = target.Record(),
                    sameTitles = matched && target.Text == sibling.Text, replaced, retired,
                    targetDowns = target.MouseDowns, siblingDowns = sibling.MouseDowns }),
                                  new UTF8Encoding(false));
                try
                {
                    if (File.Exists(path)) File.Replace(path + ".new", path, null);
                    else File.Move(path + ".new", path);
                }
                catch (IOException) { /* A simultaneous read retains the preceding complete sample. */ }
            };
            timer.Start();
            Application.Run();
        }
    }
}
