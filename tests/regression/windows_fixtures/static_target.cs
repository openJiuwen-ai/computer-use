// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
// A window whose only target does nothing when clicked, so every post-input
// observation sees exactly the pixels it saw before the input.
using System;
using System.IO;
using System.Windows.Forms;

static class StaticTarget
{
    [STAThread]
    static void Main(string[] args)
    {
        var form = new Form { Text = args[1], Width = 360, Height = 160, StartPosition = FormStartPosition.CenterScreen };
        form.Controls.Add(new Label { Text = "Static target", Name = "StaticTarget", Left = 20, Top = 30, Width = 200 });
        form.Shown += (s, e) => File.WriteAllText(args[0], "ready");
        Application.Run(form);
    }
}
