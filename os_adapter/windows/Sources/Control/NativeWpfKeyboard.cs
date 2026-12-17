// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Windows.Automation;
using System.Windows.Automation.Text;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeUiaKeyboard : INativeVirtualKeyboardProvider
    {
        static bool WpfTextBox(UiaElement element, Request r)
        {
            return element != null &&
                   Equals(NativeUiaBoundary.Property(element, AutomationElement.FrameworkIdProperty, r), "WPF") &&
                   Equals(NativeUiaBoundary.Property(element, AutomationElement.ClassNameProperty, r), "TextBox") &&
                   Equals(NativeUiaBoundary.Property(element, AutomationElement.ControlTypeProperty, r), ControlType.Edit) &&
                   Equals(NativeUiaBoundary.Property(element, AutomationElement.IsPasswordProperty, r), false) &&
                   Equals(NativeUiaBoundary.Property(element, AutomationElement.IsEnabledProperty, r), true);
        }

        // Never search the desktop or choose a sibling by appearance or tab
        // order. The WPF source resolves its own active focus scope.
        UiaElement LocalTextBox(NativeWindowRecord window, bool focused, Request r, bool inserting = false)
        {
            var handle = window.Native.Handle;
            var root = UiaElement.FromHandle(handle);
            if (root == null || !Equals(NativeUiaBoundary.Property(root, AutomationElement.FrameworkIdProperty, r), "WPF"))
                return null;
            var condition = UiaClient.Call(() => focused ?
                UiaClient.Current.CreatePropertyCondition(AutomationElement.HasKeyboardFocusProperty.Id, true) :
                UiaClient.Current.CreatePropertyCondition(AutomationElement.ClassNameProperty.Id, "TextBox"));
            var matches = UiaClient.Call(() => root.Native.FindAll((UIA.TreeScope)4, condition));
            r.Check();
            if (matches == null || focused && matches.Length != 1) return null;
            for (int i = 0; i < matches.Length; i++)
            {
                r.Check();
                var box = UiaClient.Wrap(UiaClient.Call(() => matches.GetElement(i)));
                if (inserting && focused && box != null &&
                    Equals(NativeUiaBoundary.Property(box, AutomationElement.FrameworkIdProperty, r), "WPF") &&
                    Equals(NativeUiaBoundary.Property(box, AutomationElement.ClassNameProperty, r), "Button") &&
                    Equals(NativeUiaBoundary.Property(box, AutomationElement.ControlTypeProperty, r), ControlType.Button) &&
                    Equals(NativeUiaBoundary.Property(box, AutomationElement.HasKeyboardFocusProperty, r), true))
                    throw new Failure("input_unavailable", "the window's local keyboard receiver is a button");
                if (!WpfTextBox(box, r) || store.NativeHandle(box, r) != handle || !store.Within(box, window, r))
                    continue;
                if (!focused || Equals(NativeUiaBoundary.Property(box, AutomationElement.HasKeyboardFocusProperty, r), true))
                    return box;
            }
            return null;
        }

        public KeyboardOffer InspectVirtual(Dictionary<string, object> target, string[] within, string kind,
                                            string key, KeyboardSession session, Request r)
        {
            if (kind != "insert" && kind != "key") return null;
            var window = boundary.Validate(target, within, r);
            var handle = window.Native.Handle;
            if (!Native.WpfSource(handle))
                return RestoreEditorOffer(window, target, within, kind, key, session, r);
            var node = target["node"] == null ? null : store.Node((string)target["node"], (string)target["surface"], r);
            try
            {
                if (node != null && (!WpfTextBox(node.Element, r) || store.NativeHandle(node.Element, r) != handle))
                    return null;
                bool select = key == "ctrl+a" || key == "ctrl+Home" || key == "ctrl+End";
                var prepared = session.Prepared;
                var pinned = prepared as DirectedReceiver;
                if (prepared != null && (!select || pinned == null || pinned.PinnedEditor == null)) return null;
                if (select)
                {
                    var editor = pinned != null ? pinned.PinnedEditor :
                                 node != null ? node.Element : LocalTextBox(window, true, r);
                    if (editor != null)
                        return RangeOffer(window, target, within, editor, node == null, key, r);
                }

                // On an inactive source Tab can start again at the first
                // field, and plain caret keys have no queue receiver. Restore
                // the logical editor before asking WPF to handle the key.
                var chord = key == null ? null : EditorChord.From(NativeKeys.Chord(key));
                // Restore the same keyboard receiver for unbound chords too.
                // The window, not its published command list, routes the key.
                bool localKey = key == "Tab" || chord != null;
                if (kind == "key" && !localKey && !select || !InactiveThread(handle, false) ||
                    node == null && LocalTextBox(window, false, r) == null) return null;
                if (key == "Tab") RequirePlainQueueKey();
                return new KeyboardOffer { Restore = (request, entering, acknowledged) => {
                    NativeUiaBoundary.SameWindow(window, boundary.Validate(target, within, request), request);
                    NativeInputAccess.RequireWindow(handle);
                    if (!Native.WpfSource(handle) || !InactiveThread(handle, false))
                        throw new Failure("input_unavailable", "the inactive WPF source changed before preparation");
                    if (key == "Tab") RequirePlainQueueKey();
                    // A local focus notification lets HwndKeyboardInputProvider
                    // restore its own logical element. No SetFocus, desktop
                    // activation, simulated Tab or content in this step.
                    NotifySource(handle, request, entering, acknowledged);
                    var editor = LocalTextBox(window, true, request);
                    if (editor == null || NativeWindowKeyboardFocus.Resolve(handle) != handle ||
                        node != null && NativeReadStore.Runtime(editor) != node.Runtime)
                        throw new Failure("input_unavailable", "the source did not restore the requested keyboard receiver");
                    var receiver = (DirectedReceiver)ResolveKeyboard(target, within, kind, session, request);
                    receiver.PinEditor(editor, request);
                    return receiver;
                } };
            }
            catch (COMException) { r.Check(); return null; }
            catch (ElementNotAvailableException) { r.Check(); return null; }
        }

        KeyboardOffer RangeOffer(NativeWindowRecord window, Dictionary<string, object> target, string[] within,
                                  UiaElement editor, bool followsFocus, string key, Request r)
        {
            if (SelectionRange(editor, key, r) == null) return null;
            string identity = NativeReadStore.Runtime(editor);
            if (String.IsNullOrEmpty(identity)) return null;
            var handle = window.Native.Handle;
            return new KeyboardOffer { Document = request => {
                NativeUiaBoundary.SameWindow(window, boundary.Validate(target, within, request), request);
                if (!WpfTextBox(editor, request) || NativeReadStore.Runtime(editor) != identity ||
                    store.NativeHandle(editor, request) != handle || !store.Within(editor, window, request) ||
                    followsFocus && !Equals(NativeUiaBoundary.Property(editor, AutomationElement.HasKeyboardFocusProperty, request), true))
                    throw new Failure("input_unavailable", "the original range owner changed");
                var range = SelectionRange(editor, key, request);
                if (range == null) throw new Failure("input_unavailable", "the original range became unavailable");
                NativeInputAccess.RequireWindow(handle);
                NativeUiaBoundary.SameWindow(window, boundary.Validate(target, within, request), request);
                return () => { range.Select(); Native.NoteVisualInput(); };
            } };
        }

        static UiaTextRange SelectionRange(UiaElement editor, string key, Request request)
        {
            object raw;
            request.Check();
            if (!editor.TryGetCurrentPattern(TextPattern.Pattern, out raw)) return null;
            var pattern = (UiaTextPattern)raw;
            if (pattern.SupportedTextSelection != SupportedTextSelection.Single) return null;
            var range = pattern.DocumentRange;
            if (range == null) return null;
            if (key == "ctrl+Home")
                range.MoveEndpointByRange(TextPatternRangeEndpoint.End, range, TextPatternRangeEndpoint.Start);
            else if (key == "ctrl+End")
                range.MoveEndpointByRange(TextPatternRangeEndpoint.Start, range, TextPatternRangeEndpoint.End);
            request.Check();
            return range;
        }
    }
}
