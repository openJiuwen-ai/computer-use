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
        start.WorkingDirectory = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                                              ".computer-use", "agent");
        start.UseShellExecute = false;
        start.CreateNoWindow = true;
        start.EnvironmentVariables["JIUWEN_CUA_DESKTOP_ROOT"] = root;
        try
        {
            Directory.CreateDirectory(start.WorkingDirectory);
            using (var backend = Process.Start(start))
            {
                backend.WaitForExit();
                if (backend.ExitCode == 0) return 0;
            }
        }
        catch (System.ComponentModel.Win32Exception) { }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
        var zh = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "zh";
        MessageBox.Show(zh ? "无法启动桌面助手，请检查安装。" :
                        "Could not start the desktop assistant. Please reinstall openJiuwen CUA.",
                        "openJiuwen CUA", MessageBoxButtons.OK, MessageBoxIcon.Error);
        return 1;
    }
}
