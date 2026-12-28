// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

internal static class DesktopLauncher
{
    private static int Main()
    {
        var root = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "resources");
        var start = new ProcessStartInfo(Path.Combine(root, "python", "python.exe"),
                                         "-I -B -m computer_use_agent.cli.live --async-agent");
        start.WorkingDirectory = root;
        start.UseShellExecute = false;
        start.CreateNoWindow = true;
        start.EnvironmentVariables["JIUWEN_CUA_DESKTOP_ROOT"] = root;
        try
        {
            using (var backend = Process.Start(start))
            {
                backend.WaitForExit();
                if (backend.ExitCode == 0) return 0;
            }
        }
        catch (System.ComponentModel.Win32Exception) { }
        MessageBox.Show("Could not start the desktop assistant. Please reinstall openJiuwen CUA.",
                        "openJiuwen CUA", MessageBoxButtons.OK, MessageBoxIcon.Error);
        return 1;
    }
}
