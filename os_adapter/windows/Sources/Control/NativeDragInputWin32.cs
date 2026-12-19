// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Security.Principal;
using System.Threading;

namespace ComputerUse.Windows
{
    // Both ordinary operations and persistent gestures use the existing
    // session-local desktop lease domain. Acquire/release stay on one thread.
    internal sealed class NativeDesktopLease : IDisposable
    {
        Mutex mutex;
        bool held;
        internal NativeDesktopLease(Request request)
        {
            using (var identity = WindowsIdentity.GetCurrent())
                mutex = new Mutex(false, "Local\\ComputerUse-" + identity.User.Value);
            try
            {
                while (!held)
                {
                    request.Check();
                    try { held = mutex.WaitOne(25); }
                    catch (AbandonedMutexException) { held = true; }
                }
                request.Check();
            }
            catch { Dispose(); throw; }
        }
        public void Dispose()
        {
            if (mutex == null) return;
            if (held) { mutex.ReleaseMutex(); held = false; }
            mutex.Dispose();
            mutex = null;
        }
    }

    internal sealed class NativeDragInputWin32 : INativeDragInput
    {
        readonly NativeWindowsPointer pointer;
        internal NativeDragInputWin32(bool globalInputAllowed)
        {
            pointer = new NativeWindowsPointer(null, null, globalInputAllowed);
        }
        public IDisposable Acquire(Request request) { return new NativeDesktopLease(request); }
        public void RequireIdle(Request request) { pointer.RequireIdle(request); RequireDesktop(); }
        public void RequireDesktop()
        {
            string reason;
            if (!Native.Interactive(out reason, requireForeground: false))
                throw Failure.DesktopUnavailable("Original input desktop is unavailable: " + reason);
            NativeDesktopState.RequireInput();
        }
        public NativeCaptureGeometry Screen(NativePointerPoint[] points, Request request)
        {
            RequireDesktop();
            return pointer.ScreenFor(points, request);
        }
        public int Send(NativePointerEvent[] events, Request request) { return pointer.Send(events); }
    }
}
