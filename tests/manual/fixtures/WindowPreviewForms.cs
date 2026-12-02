// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
using System;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

class WindowPreviewForm : Form
{
    [DllImport("user32.dll")]
    static extern bool ShowWindow(IntPtr window, int how);
    [DllImport("user32.dll")]
    static extern IntPtr GetDC(IntPtr window);
    [DllImport("user32.dll")]
    static extern int ReleaseDC(IntPtr window, IntPtr dc);
    [DllImport("gdi32.dll")]
    static extern uint GetPixel(IntPtr dc, int x, int y);

    WindowPreviewForm(string name, Color color, int x, string commands = null)
    {
        Text = name;
        BackColor = color;
        Size = new Size(360, 240);
        StartPosition = FormStartPosition.Manual;
        Location = new Point(x, 170);
        var button = new Button { Text = "Change preview color", AutoSize = true };
        int clicks = 0;
        button.Click += (sender, args) => {
            BackColor = Color.Lime;
            if (commands != null)
                File.WriteAllText(Path.Combine(commands, "click-count"), (++clicks).ToString());
        };
        var label = new Label { Top = 40, AutoSize = true };
        Controls.Add(button);
        Controls.Add(label);
        int count = 0;
        bool restoring = false;
        var timer = new Timer { Interval = 350 };
        timer.Tick += (sender, args) => {
            label.Text = (++count).ToString();
            if (commands == null) return;
            if (Take(commands, "minimize")) {
                ShowWindow(Handle, 7); // SW_SHOWMINNOACTIVE
                BackColor = Color.Magenta;
            }
            if (Take(commands, "restore")) {
                ShowWindow(Handle, 4); // SW_SHOWNOACTIVATE
                restoring = true;
            }
            if (restoring) {
                Refresh();
                var dc = GetDC(Handle);
                if (dc != IntPtr.Zero) {
                    try {
                        if (GetPixel(dc, ClientSize.Width / 2, ClientSize.Height / 2) == 0x00ff00ff) {
                            File.WriteAllText(Path.Combine(commands, "restored-pixel"), "magenta");
                            restoring = false;
                        }
                    }
                    finally { ReleaseDC(Handle, dc); }
                }
            }
            if (Take(commands, "resize")) Size = new Size(900, 360);
        };
        timer.Start();
        FormClosed += (sender, args) => timer.Dispose();
    }

    protected override bool ShowWithoutActivation { get { return true; } }

    static bool Take(string commands, string name)
    {
        string path = Path.Combine(commands, name);
        if (!File.Exists(path)) return false;
        File.Delete(path);
        return true;
    }

    [STAThread]
    static void Main(string[] args)
    {
        using (var red = new WindowPreviewForm(args[0] + " red", Color.Red, 20))
        using (var blue = new WindowPreviewForm(args[0] + " blue", Color.Blue, 400, args[1]))
        {
            red.Show();
            blue.Show();
            Application.Run();
        }
    }
}
