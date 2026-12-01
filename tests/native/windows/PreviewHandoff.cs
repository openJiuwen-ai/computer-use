// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
using System;
using System.Collections.Generic;
using System.Threading;

namespace ComputerUse.Windows
{
    // The production preview coordinator runs unchanged. These ports let the capture
    // process bind its item after the parent's last HWND check, without using a desktop.
    internal static class Native
    {
        internal static volatile bool GenerationTrackingAvailable;
    }

    internal sealed class Window
    {
        internal IntPtr Handle;
        internal uint Pid;
        internal long Started, Generation;
        internal string Scope, Name;
        internal void Validate()
        {
            if (PreviewHandoff.Replaced) throw new InvalidOperationException("the original HWND was destroyed");
        }
    }

    internal sealed class NativeChildProcess : IDisposable
    {
        internal NativeChildProcess(string argument, string executable) { }
        internal void Send(object value)
        {
            var p = Wire.Object(value);
            if (p.ContainsKey("handle"))
            {
                // The WGC process has just bound the supplied handle, possibly after reuse.
                PreviewHandoff.Replaced = PreviewHandoff.ReplaceDuringBind;
            }
            if (p.ContainsKey("key"))
            {
                PreviewHandoff.Authorized = true;
                PreviewHandoff.Completed.Set();
            }
        }
        internal string Poll(int timeout) { return "bound"; }
        public void Dispose() { PreviewHandoff.Completed.Set(); }
    }

    internal static class PreviewHandoff
    {
        internal static readonly ManualResetEvent Completed = new ManualResetEvent(false);
        internal static volatile bool Replaced, ReplaceDuringBind, Authorized;

        static void Main()
        {
            Check(false);
            Check(true);
            Check(false, false);
        }

        internal static void Check(bool replace, bool tracking = true)
        {
            Completed.Reset();
            Replaced = Authorized = false;
            Native.GenerationTrackingAvailable = tracking;
            ReplaceDuringBind = replace;
            var preview = new WindowPreview();
            var entry = Wire.Obj("handle", 1, "pid", 7, "started", "13", "surface", "original", "name", "editor");
            var config = Wire.Obj("surface", "original", "key", new String('a', 48), "port", 8000);
            preview.Configure(config, entry, 0);
            if (!Completed.WaitOne(4000))
                throw new Exception("preview handoff did not finish");
            if (Authorized && !tracking)
                throw new Exception("a window without lifetime tracking received preview credentials");
            if (Authorized && replace)
                throw new Exception("a reused HWND received the original window's preview credential");
            if (!Authorized && tracking && !replace)
                throw new Exception("the verified original capture item was not authorized");
        }
    }
}
