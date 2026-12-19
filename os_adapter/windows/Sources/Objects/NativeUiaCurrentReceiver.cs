// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    // GetFocusedElement and RawViewWalker.GetParentElement are passive native
    // queries. No SetFocus, activation, search or input preparation occurs here.
    internal sealed class NativeUiaCurrentReceiver : INativeCurrentReceiverProvider
    {
        readonly NativeReadStore store;
        readonly NativeUiaBoundary boundary;
        internal NativeUiaCurrentReceiver(NativeReadStore store)
        {
            this.store = store;
            boundary = new NativeUiaBoundary(store);
        }

        sealed class Tree : INativeCurrentReceiverTree
        {
            readonly NativeReadStore store;
            readonly NativeWindowRecord window;
            readonly bool addressed;
            internal Tree(NativeReadStore store, NativeWindowRecord window, bool addressed)
            {
                this.store = store;
                this.window = window;
                this.addressed = addressed;
            }

            static T Query<T>(Request r, Func<T> query)
            {
                r.Check();
                try
                {
                    var result = query();
                    r.Check();
                    return result;
                }
                catch (Failure)
                {
                    throw;
                }
                catch (Exception error)
                {
                    r.Check();
                    throw new Failure("observation_incomplete", "UIA focus provider query failed: " + error.Message);
                }
            }

            public object Focused(Request r)
            {
                return Query(r, () => {
                    // UIA's desktop focus normally belongs to the covering
                    // application. Only walk a recipient of this window.
                    IntPtr root = window.Native.Handle;
                    if (!addressed || Native.GetForegroundWindow() == root)
                        return UiaElement.FocusedElement;
                    var local = NativeWindowKeyboardFocus.Resolve(root);
                    return local == IntPtr.Zero ? null : UiaElement.FromHandle(local);
                });
            }

            public object Parent(object element, Request r)
            {
                return Query(r, () => UiaClient.Parent((UiaElement)element));
            }

            public string Identity(object element, Request r)
            {
                return Query(r, () => NativeReadStore.Runtime((UiaElement)element));
            }

            public string Retain(object element, Request r)
            {
                return Query(r, () => store.Keep((UiaElement)element, window, r));
            }
        }

        // Some editors are exposed as Panes with scroll-bar children. A
        // directed request for that exact HWND is not a request to forward
        // to whatever owns the desktop focus.
        static IntPtr ExactEditor(NativeNodeRecord node, NativeWindowRecord window, Request r)
        {
            try
            {
                var raw = NativeUiaBoundary.Property(node.Element, AutomationElement.NativeWindowHandleProperty, r);
                var handle = raw is int ? new IntPtr((int)raw) : IntPtr.Zero;
                if (handle == IntPtr.Zero || !Native.Inside(window.Native.Handle, handle) ||
                    !ScintillaInput.Matches(NativeCharacterWin32.ClassIdentity(handle))) return IntPtr.Zero;
                var original = UiaElement.FromHandle(handle);
                return original != null && !String.IsNullOrEmpty(node.Runtime) &&
                       NativeReadStore.Runtime(original) == node.Runtime ? handle : IntPtr.Zero;
            }
            catch (COMException) { r.Check(); return IntPtr.Zero; }
            catch (ElementNotAvailableException) { r.Check(); return IntPtr.Zero; }
        }

        public NativeCurrentReceiverEvidence Read(Dictionary<string, object> scope, Request r, bool local, bool addressed)
        {
            var window = boundary.Validate(scope, new string[0], r);
            var node = store.Node((string)scope["node"], (string)scope["surface"], r);
            Action check = () => NativeUiaBoundary.SameWindow(window, boundary.Validate(scope, new string[0], r), r);
            var editor = local ? ExactEditor(node, window, r) : IntPtr.Zero;
            if (editor != IntPtr.Zero)
            {
                // The first positive receiver can precede the offer. Preserve
                // its document without making the UIA role depend on a reply.
                ulong? document = null;
                try { document = NativeEditorQuery.Document(editor, r); }
                catch (InputProbeUnavailable) { r.Check(); }
                check();
                return new NativeCurrentReceiverEvidence("confirmed", node.Id, source: "nativeEditor",
                                                         editorDocument: document);
            }
            var current = CurrentReceiverPath.Read(node.Element, node.Id, new Tree(store, node.Window, addressed), r, check);
            if (!addressed || current.State == "confirmed" || current.State == "conflict") return current;

            // Missing focus cannot invalidate the container's *own* receiver.
            // A shared ancestor HWND alone cannot identify this object.
            var handle = store.NativeHandle(node.Element, r);
            if (handle == IntPtr.Zero || !Native.Inside(window.Native.Handle, handle) ||
                !NativeUiaKeyboard.OwnWindow(node, handle, r)) return current;
            check();
            return new NativeCurrentReceiverEvidence("confirmed", node.Id, source: "nativeWindow");
        }
    }
}
