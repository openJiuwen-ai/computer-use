// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Drawing;
using System.Windows.Forms;

namespace ComputerUse.Windows
{
    // Ctrl+L is handled by the WinForms message loop, not by a synchronous
    // WM_KEYDOWN sent straight to the window procedure.
    internal sealed class ForegroundAccelerator : Form
    {
        ForegroundAccelerator()
        {
            Text = "ForegroundAccelerator";
            Width = 420;
            Height = 180;
            StartPosition = FormStartPosition.CenterScreen;
            Controls.Add(new Label
            {
                Dock = DockStyle.Fill,
                TextAlign = ContentAlignment.MiddleCenter,
                Text = "waiting",
            });
        }

        protected override bool ProcessCmdKey(ref Message msg, Keys keyData)
        {
            if (keyData == (Keys.Control | Keys.L))
            {
                Text = "AcceleratorReceived";
                return true;
            }
            return base.ProcessCmdKey(ref msg, keyData);
        }

        [STAThread]
        static void Main()
        {
            Application.EnableVisualStyles();
            Application.Run(new ForegroundAccelerator());
        }
    }
}
