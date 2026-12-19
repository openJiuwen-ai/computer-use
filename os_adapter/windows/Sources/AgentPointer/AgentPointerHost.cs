// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace ComputerUse.Windows
{
    // UI Automation can query every desktop HWND before the driver can filter
    // decorations. Keep its message pump independent of the renderer and pipe.
    internal static class AgentPointerHost
    {
        // Only the background display sender asks for the window. The driver
        // never joins this thread, even when the renderer has stopped reading.
        internal static long Start(int renderer)
        {
            var ready = new TaskCompletionSource<long>();
            var pump = new Thread(() => Run(renderer, ready)) { IsBackground = true, Name = "Pointer window" };
            pump.SetApartmentState(ApartmentState.STA);
            pump.Start();
            return ready.Task.GetAwaiter().GetResult();
        }

        static void Run(int renderer, TaskCompletionSource<long> ready)
        {
            try
            {
                using (var process = Process.GetProcessById(renderer))
                using (var window = new DesktopDecorationWindow(DesktopDecorationWindow.PointerTitle))
                using (var timer = new System.Windows.Forms.Timer { Interval = 100 })
                {
                    if (!window.CaptureExcluded || !window.BindRenderer(renderer)) return;
                    timer.Tick += (sender, args) =>
                    {
                        try { if (!process.HasExited) return; }
                        catch (Exception) { }
                        Application.ExitThread();
                    };
                    timer.Start();
                    ready.SetResult(window.Handle.ToInt64());
                    Application.Run();
                }
            }
            catch (Exception) { }
            finally { ready.TrySetResult(0); }
        }
    }
}
