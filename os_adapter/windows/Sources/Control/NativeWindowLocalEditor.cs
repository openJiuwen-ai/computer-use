// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;
using System.Windows.Automation;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    // Shared presentation sources can retain a logical editor while both
    // GUITHREADINFO.hwndFocus and UIA HasKeyboardFocus are clear. Query the
    // source's own MSAA focus, never the desktop or the last clicked point.
    internal sealed class NativeWindowLocalEditor
    {
        readonly UIA.IAccessible client, text;
        readonly UiaElement editor;
        readonly string identity;

        NativeWindowLocalEditor(UIA.IAccessible client, UIA.IAccessible text, UiaElement editor, string identity)
        {
            this.client = client;
            this.text = text;
            this.editor = editor;
            this.identity = identity;
        }

        static UIA.IAccessible FocusedText(UIA.IAccessible client)
        {
            var active = client.accFocus as UIA.IAccessible;
            return active != null && Equals(active.get_accRole(0), 0x2a) ? active : null; // ROLE_SYSTEM_TEXT
        }

        internal static bool Matches(UiaElement element, UIA.IAccessible focus, out NativePointerPoint point)
        {
            point = new NativePointerPoint();
            return element.Native.CurrentControlType == ControlType.Edit.Id && MatchesPeer(element, focus, out point);
        }

        // Role and writable-range evidence belong to the calling route.
        internal static bool MatchesPeer(UiaElement element, UIA.IAccessible focus, out NativePointerPoint point)
        {
            point = new NativePointerPoint();
            if (focus == null) return false;
            int left, top, width, height;
            focus.accLocation(out left, out top, out width, out height, 0);
            var rect = element.Native.CurrentBoundingRectangle;
            if (width <= 0 || height <= 0 || rect.left != left || rect.top != top ||
                rect.right != left + width || rect.bottom != top + height) return false;
            point = new NativePointerPoint(left + width / 2, top + height / 2);
            return (focus.get_accName(0) ?? "") == (element.Native.CurrentName ?? "");
        }

        internal static NativeWindowLocalEditor Find(NativeReadStore store, IntPtr handle, NativeNodeRecord requested,
                                                      Request r)
        {
            if (handle == IntPtr.Zero) return null;
            r.Check();
            try
            {
                var client = NativeAccessibleReference.Client(handle);
                if (client == null) return null;
                var focus = FocusedText(client);
                if (focus == null) return null;
                var host = UiaElement.FromHandle(handle);
                if (host == null) return null;
                var editor = requested == null ? null : requested.Element;
                NativePointerPoint point;
                if (editor == null)
                {
                    var condition = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                        AutomationElement.ControlTypeProperty.Id, ControlType.Edit.Id));
                    var editors = UiaClient.Call(() => host.Native.FindAll((UIA.TreeScope)4, condition));
                    int count = editors == null ? 0 : editors.Length;
                    for (int i = 0; i < count; i++)
                    {
                        r.Check();
                        var candidate = UiaClient.Wrap(UiaClient.Call(() => editors.GetElement(i)));
                        if (candidate == null || !Matches(candidate, focus, out point)) continue;
                        if (editor != null) return null;
                        editor = candidate;
                    }
                }
                if (editor == null || !Matches(editor, focus, out point) || store.NativeHandle(editor, r) != handle)
                    return null;
                var identity = NativeReadStore.Runtime(editor);
                if (String.IsNullOrEmpty(identity) || requested != null && requested.Runtime != identity ||
                    !NativeWindowsPointer.LocalElementHit(editor, identity, host, point, r)) return null;
                return new NativeWindowLocalEditor(client, focus, editor, identity);
            }
            catch (COMException) { r.Check(); return null; }
            catch (ElementNotAvailableException) { r.Check(); return null; }
            catch (InvalidOperationException) { r.Check(); return null; }
        }

        int? Length(Request r)
        {
            r.Check();
            try
            {
                const int Protected = 0x20000000;
                var state = text.get_accState(0);
                if (!(state is int) || ((int)state & Protected) != 0 || editor.Native.CurrentIsPassword != 0) return null;
                var value = text.get_accValue(0);
                return value == null ? (int?)null : value.Length;
            }
            catch (COMException) { r.Check(); return null; }
            catch (ElementNotAvailableException) { r.Check(); return null; }
        }

        // A shared host may queue the actual edit behind its window
        // procedure. Observe the previous character's progress before
        // checking focus for the next one. Length is a scheduling hint:
        // masked, filtered and same-length edits can leave it unchanged.
        // No value is retained or used as an identity or success test.
        internal Action ObserveEdit(Request r)
        {
            int? before = Length(r);
            return () => {
                double until = Math.Min(r.Deadline, Wire.Now + 60);
                while (Wire.Now + 1 < until)
                {
                    if (before.HasValue && Length(r) != before) return;
                    if (!Current(r))
                        throw new Failure("input_unavailable", "the original window changed its local editor");
                    r.Wait(1);
                    if (!before.HasValue) return;
                }
            };
        }

        internal bool Current(Request r)
        {
            r.Check();
            try
            {
                NativePointerPoint point;
                return NativeReadStore.Runtime(editor) == identity && Matches(editor, FocusedText(client), out point);
            }
            catch (COMException) { r.Check(); return false; }
            catch (ElementNotAvailableException) { r.Check(); return false; }
            catch (InvalidOperationException) { r.Check(); return false; }
        }
    }
}
