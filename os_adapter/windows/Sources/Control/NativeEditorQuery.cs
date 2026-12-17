// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    internal static class NativeEditorQuery
    {
        [DllImport("user32.dll")]
        static extern bool EnumChildWindows(IntPtr parent, Native.EnumProc visit, IntPtr arg);

        static List<IntPtr> Children(IntPtr root)
        {
            var children = new List<IntPtr>();
            EnumChildWindows(root, (h, _) => { children.Add(h); return true; }, IntPtr.Zero);
            return children;
        }

        // Retain eligible destinations, never choose a child by its order,
        // name or uniqueness. Only the host's actual focus transition can
        // select one of them. Do not send a focus message to an editor.
        internal sealed class InactiveView
        {
            internal Window View;
            internal ulong Document;
        }

        internal static Dictionary<IntPtr, InactiveView> InactiveViews(Window root, string key, Request r,
                                                                        Dictionary<IntPtr, InactiveView> original = null)
        {
            var result = new Dictionary<IntPtr, InactiveView>();
            uint pid;
            uint thread = Native.GetWindowThreadProcessId(root.Handle, out pid);
            if (thread == 0 || pid != root.Pid) return result;
            foreach (var h in Children(root.Handle))
            {
                r.Check();
                if (Native.GetAncestor(h, 1) != root.Handle || !Native.IsWindowVisible(h) || !Native.IsWindowEnabled(h) ||
                    Native.GetWindowThreadProcessId(h, out pid) != thread || pid != root.Pid) continue;
                var classes = NativeCharacterWin32.ClassIdentity(h);
                if (!classes.Unicode || !ScintillaInput.Matches(classes)) continue;
                var view = root.BindReceiver(h);
                try
                {
                    ulong document = ScintillaInput.InactiveDocument(key, message => Scalar(h, message, r, 100));
                    if (document == 0) continue;
                    CheckTabs(TabStrips(root.Handle, h, r), h, r);
                    InactiveView initial;
                    if (original != null && (!original.TryGetValue(h, out initial) ||
                        initial.View.Generation != view.Generation || initial.Document != document)) continue;
                    result[h] = new InactiveView { View = view, Document = document };
                }
                catch (Failure failure)
                {
                    r.Check();
                    if (failure.Code != "input_unavailable") throw;
                }
            }
            return result;
        }

        internal static Dictionary<IntPtr, long> TabStrips(IntPtr root, IntPtr view, Request r)
        {
            var result = new Dictionary<IntPtr, long>();
            uint pid;
            var thread = Native.GetWindowThreadProcessId(view, out pid);
            if (thread == 0 || root == view) return result;
            foreach (var h in Children(root))
            {
                r.Check();
                uint process;
                if (h == view || Native.GetWindowThreadProcessId(h, out process) != thread || process != pid ||
                    Native.Inside(h, view) || !SameRegion(h, view)) continue;
                var generation = Native.Generation(h);
                if (ScintillaTabs.Matches(NativeCharacterWin32.ClassEvidence(h, r))) result[h] = generation;
            }
            return result;
        }

        static bool SameRegion(IntPtr h, IntPtr view)
        {
            var parent = Native.GetAncestor(h, 1);
            Native.RECT tabs, editor;
            return parent != IntPtr.Zero && Native.Inside(parent, view) && Native.IsWindowVisible(h) &&
                Native.GetWindowRect(h, out tabs) && Native.GetWindowRect(view, out editor) &&
                ScintillaTabs.CoversView(tabs.Box, editor.Box);
        }

        internal static void CheckTabs(Dictionary<IntPtr, long> strips, IntPtr view, Request r)
        {
            if (strips == null) return;
            foreach (var strip in strips)
            {
                var h = strip.Key;
                if (Native.Generation(h) != strip.Value || !SameRegion(h, view)) continue;
                try { ScintillaTabs.Check(message => Scalar(h, message, r, 80)); }
                catch (InputProbeUnavailable) { r.Check(); } // No evidence about this optional sibling.
            }
        }

        internal static ulong Document(IntPtr handle, Request request)
        {
            return Scalar(handle, 2357, request, 250); // SCI_GETDOCPOINTER
        }

        internal static ulong Scalar(IntPtr handle, uint message, Request request, int limit)
        {
            request.Check();
            UIntPtr value;
            if (Native.SendMessageTimeoutRaw(handle, message, IntPtr.Zero, IntPtr.Zero, 2 | 32,
                (uint)Math.Max(1, Math.Min(limit, request.Deadline - Wire.Now)), out value) == IntPtr.Zero)
            {
                request.Check();
                throw new InputProbeUnavailable();
            }
            return value.ToUInt64();
        }
    }
}
