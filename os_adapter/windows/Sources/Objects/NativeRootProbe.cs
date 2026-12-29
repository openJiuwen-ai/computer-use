// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using UIA = NativeUIA;
using System.Collections.Generic;
using System.Collections.Concurrent;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    // Optional UIA enrichment cannot hold the Win32 window catalogue hostage.
    // The enrichment thread lives until worker exit, preserving COM apartment
    // lifetime for retained objects. Both threads belong to the process MTA. Nothing is retained in the store
    // until this task completes. A timeout returns no UIA objects and marks the
    // entire containing worker for termination by its supervisor after reply.
    internal sealed class NativeRootProbe
    {
        readonly BlockingCollection<Action> work = new BlockingCollection<Action>();
        bool blocked;
        internal bool Blocked
        {
            get
            {
                return blocked;
            }
        }

        internal NativeRootProbe()
        {
            var thread = new Thread(() =>
            {
                foreach (var action in work.GetConsumingEnumerable())
                    action();
            });
            thread.IsBackground = true;
            thread.SetApartmentState(ApartmentState.MTA);
            thread.Start();
        }

        // Reuse the worker's MTA. Only the COM call runs here, never the
        // request's cache, store, traversal or error handling.
        internal Leaf FirstChild(UiaElement element, Request request, double until)
        {
            if (blocked)
                return null;
            var completion = new TaskCompletionSource<UiaElement>();
            work.Add(() =>
            {
                try { completion.SetResult(UiaClient.FirstChild(element)); }
                catch (Exception error) { completion.SetException(error); }
            });
            return new Leaf(this, completion.Task, request, until);
        }

        // The provider cannot be interrupted safely. Stop waiting at the
        // original observation boundary and retire the worker after reply.
        internal sealed class Leaf : IDisposable
        {
            readonly NativeRootProbe worker;
            readonly Task<UiaElement> task;
            readonly Request request;
            readonly double until;

            internal Leaf(NativeRootProbe worker, Task<UiaElement> task, Request request, double until)
            {
                this.worker = worker;
                this.task = task;
                this.request = request;
                this.until = until;
            }

            internal UiaElement Read()
            {
                if (!WaitForProbe(task, request, until))
                    throw new NativeFieldUnavailable("timeout", "UIA first-child probe exceeded the observation budget");
                return task.GetAwaiter().GetResult();
            }

            public void Dispose()
            {
                // Field collection may fail before Read. Never join a stalled
                // provider in cleanup or overwrite the original exception.
                if (!task.IsCompleted)
                    worker.blocked = true;
            }
        }

        static bool WaitForProbe(Task task, Request request, double until)
        {
            request.Check();
            if (task.IsCompleted)
                return true;
            until = Math.Min(until, request.Deadline);
            Task[] tasks = { task };
            while (!task.IsCompleted && Wire.Now < until)
            {
                // Wake on completion, and check cancellation during a stall.
                Task.WaitAny(tasks, Math.Min(10, Math.Max(1, (int)Math.Ceiling(until - Wire.Now))));
                request.Check();
            }
            return task.IsCompleted;
        }

        internal sealed class Root
        {
            internal UiaElement Element;
            internal bool? Modal;
            internal ControlType PopupRole;
            internal IntPtr MenuParent;
            internal string Error;
        }

        internal static Dictionary<string, object> MenuContent(ControlType popupRole, string owner)
        {
            if (popupRole != ControlType.Menu)
                return null;
            // An owned menu has its own HWND and pixels. An owner relationship
            // does not prove that the host AX tree contains the menu body.
            return Wire.Obj("kind", "menu", "host", owner, "evidence", "UIA.ControlType.Menu");
        }

        internal static NativeWindowRecord[] Candidates(NativeWindowRecord[] windows, string rootWindow)
        {
            return rootWindow == null ? windows : windows.Where(window => window.Native.Ref == rootWindow).ToArray();
        }

        internal Dictionary<IntPtr, Root> Read(NativeWindowRecord[] windows, Request request)
        {
            if (blocked)
                return null;
            var completion = new TaskCompletionSource<Dictionary<IntPtr, Root>>();
            work.Add(() =>
            {
                try
                {
                    var roots = new Dictionary<IntPtr, Root>();
                    foreach (var window in windows)
                    {
                        var result = new Root();
                        roots[window.Native.Handle] = result;
                        try
                        {
                            window.Native.Validate();
                            result.Element = UiaElement.FromHandle(window.Native.Handle);
                            if (result.Element != null)
                            {
                                object pattern;
                                if (result.Element.TryGetCurrentPattern(WindowPattern.Pattern, out pattern))
                                    result.Modal = ((UIA.IUIAutomationWindowPattern)pattern).CurrentIsModal != 0;
                                const int GwlStyle = -16;
                                const long WsPopup = 0x80000000L;
                                if ((Native.GetWindowLongPtr(window.Native.Handle, GwlStyle).ToInt64() & WsPopup) != 0)
                                    result.PopupRole = result.Element.GetCurrentPropertyValue(
                                        AutomationElement.ControlTypeProperty, true) as ControlType;
                                if (result.PopupRole == ControlType.Menu &&
                                    result.Element.Native.CurrentNativeWindowHandle == window.Native.Handle)
                                {
                                    var parent = UiaClient.Parent(result.Element);
                                    if (parent != null) result.MenuParent = parent.Native.CurrentNativeWindowHandle;
                                }
                            }
                        }
                        catch (Exception error)
                        {
                            result.Error = NativeReadStore.Text(error.Message);
                        }
                    }

                    completion.SetResult(roots);
                }
                catch (Exception error)
                {
                    completion.SetException(error);
                }
            });
            double until = Math.Min(request.Deadline, Wire.Now + 1000);
            try
            {
                return WaitForProbe(completion.Task, request, until)
                           ? completion.Task.GetAwaiter().GetResult() : null;
            }
            finally
            {
                blocked = !completion.Task.IsCompleted;
            }
        }
    }
}
