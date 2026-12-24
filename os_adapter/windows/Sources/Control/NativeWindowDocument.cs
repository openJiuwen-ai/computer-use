// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;
using System.Windows.Automation;
using System.Windows.Automation.Text;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    // The document provider is often a separate accessibility HWND, not
    // the window which processes key events. Keep both original identities.
    // A provider can report the previous focused edit after a selection.
    // For an Element confirm the retained editor on the live focus branch
    // even when its frame already has keyboard focus.
    internal sealed class NativeWindowDocument
    {
        readonly Window frame, provider;
        readonly UiaElement document;
        readonly string identity;
        readonly NativeReadStore store;
        UiaElement edit;
        string editIdentity;
        UIA.IUIAutomationLegacyIAccessiblePattern selection;
        bool active, established;
        UIA.IAccessible providerClient, liveRegion;

        internal static void AllowInitialRender(Window frame, Request request)
        {
            // Before final resolution, never between input edges. No frame
            // arrival is required to proceed and no input is replayed.
            if (frame == null || frame.Started <= 0) return;
            double started = new DateTimeOffset(frame.Started, TimeSpan.Zero).ToUnixTimeMilliseconds();
            int delay;
            while ((delay = NativeDocumentStart.Next(started, frame.FirstSeen, Wire.Now, request.Deadline,
                                                      () => Native.DetachedDocumentFrame(frame.Handle))) > 0)
                request.Wait(delay);
        }

        NativeWindowDocument(NativeReadStore store, Window frame, UiaElement document, IntPtr handle)
        {
            this.store = store;
            this.frame = frame;
            this.document = document;
            identity = NativeReadStore.Runtime(document);
            provider = new Window { Handle = handle, Pid = frame.Pid, Started = frame.Started,
                                    Generation = Native.Generation(handle) };
            provider.Validate();
        }

        static bool Visible(UiaElement element)
        {
            if (element.Native.CurrentIsOffscreen != 0) return false;
            var b = element.Native.CurrentBoundingRectangle;
            return b.right > b.left && b.bottom > b.top;
        }

        internal static NativeWindowDocument Find(NativeReadStore store, Window frame, Request r)
        {
            try
            {
                var surface = UiaElement.FromHandle(frame.Handle);
                if (surface == null) return null;
                NativeAccessibleReference.RequestDocument(frame, surface, r, r.Deadline);
                var query = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                    AutomationElement.ControlTypeProperty.Id, ControlType.Document.Id));
                var all = UiaClient.Call(() => surface.Native.FindAll((UIA.TreeScope)4, query));
                NativeWindowDocument result = null;
                foreach (var doc in UiaClient.Elements(all))
                {
                    r.Check();
                    if (!Visible(doc)) continue;
                    var handle = store.NativeHandle(doc, r);
                    if (handle == IntPtr.Zero || handle == frame.Handle || Native.PID(handle) != frame.Pid) continue;
                    if (result != null)
                    {
                        if (result.provider.Handle != handle) return null;
                        continue;
                    }
                    result = new NativeWindowDocument(store, frame, doc, handle);
                }
                return result;
            }
            catch (COMException) { r.Check(); return null; }
            catch (ElementNotAvailableException) { r.Check(); return null; }
        }

        static UIA.IUIAutomationLegacyIAccessiblePattern Legacy(UiaElement edit)
        {
            return edit.Native.GetCurrentPattern((int)UIA.UIA_PatternIds.UIA_LegacyIAccessiblePatternId)
                as UIA.IUIAutomationLegacyIAccessiblePattern;
        }

        // A document's editable region need not advertise role=textbox.
        internal static bool EditorRole(UiaElement element)
        {
            int type = element.Native.CurrentControlType;
            return type == ControlType.Edit.Id || type == ControlType.Group.Id;
        }

        // A focusable Group alone is also a normal container. Require
        // independent evidence that its text range accepts edits.
        internal static bool WritableGroup(UiaElement element, Request r)
        {
            return element.Native.CurrentControlType == ControlType.Group.Id && Editor(element, Legacy(element), r);
        }

        static bool Editor(UiaElement element, UIA.IUIAutomationLegacyIAccessiblePattern legacy, Request r)
        {
            if (legacy == null || legacy.CurrentChildId != 0) return false;
            int type = element.Native.CurrentControlType;
            if (type == ControlType.Edit.Id) return legacy.CurrentRole == 0x2a; // ROLE_SYSTEM_TEXT
            return type == ControlType.Group.Id && legacy.CurrentRole == 0x14 && // ROLE_SYSTEM_GROUPING
                   element.Native.CurrentIsKeyboardFocusable != 0 &&
                   NativeUiaKeyboard.ReadOnly(element, TextPattern.Pattern, r) == false &&
                   NativeUiaKeyboard.ReadOnly(element, ValuePattern.Pattern, r) != true;
        }

        internal static NativeWindowDocument ForEditor(NativeReadStore store, Window frame, UiaElement element,
                                                       string runtime, IntPtr handle, Request r)
        {
            if (handle == IntPtr.Zero || handle == frame.Handle || Native.PID(handle) != frame.Pid) return null;
            try
            {
                // Keyboard targets can be zero-sized input proxies. Their
                // identity comes from the document and the local focus branch.
                var legacy = Legacy(element);
                if (!Editor(element, legacy, r)) return null;
                var parent = UiaClient.Parent(element);
                for (int n = 0; parent != null && n < 128; n++, parent = UiaClient.Parent(parent))
                {
                    r.Check();
                    if (parent.Native.CurrentControlType != ControlType.Document.Id) continue;
                    if (!Visible(parent) || store.NativeHandle(parent, r) != handle) return null;
                    return new NativeWindowDocument(store, frame, parent, handle) {
                        edit = element, editIdentity = runtime, selection = legacy
                    };
                }
            }
            catch (COMException) { r.Check(); }
            catch (ElementNotAvailableException) { r.Check(); }
            return null;
        }

        UiaElement FocusedPeer(Request r)
        {
            var condition = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                AutomationElement.HasKeyboardFocusProperty.Id, true));
            var current = UiaClient.Wrap(UiaClient.Call(() => document.Native.FindFirst((UIA.TreeScope)4, condition)));
            return current != null && store.NativeHandle(current, r) == provider.Handle ? current : null;
        }

        // An App insert establishes its receiver on activation. Keep that
        // first peer for the whole string, even if a page changes its DOM
        // focus without ever changing the shared native focus HWND.
        bool PinFocusedEdit(UIA.IAccessible focus, Request r)
        {
            if (edit == null)
            {
                var current = FocusedPeer(r);
                if (current == null) return false;
                var candidate = Legacy(current);
                if (!Editor(current, candidate, r) || !MatchesFocus(current, candidate, focus)) return false;
                editIdentity = NativeReadStore.Runtime(current);
                if (String.IsNullOrEmpty(editIdentity)) return false;
                edit = current;
                selection = candidate;
                return true;
            }
            if (MatchesFocus(edit, selection, focus)) return true;
            return RetainedFocus(r);
        }

        bool RetainedFocus(Request r)
        {
            if (edit.Native.CurrentHasKeyboardFocus == 0) return false;
            var exact = FocusedPeer(r);
            return exact != null && !String.IsNullOrEmpty(editIdentity) &&
                   NativeReadStore.Runtime(exact) == editIdentity;
        }

        static bool MatchesFocus(UiaElement current, UIA.IUIAutomationLegacyIAccessiblePattern legacy,
                                 UIA.IAccessible focus)
        {
            NativePointerPoint point;
            return current.Native.CurrentHasKeyboardFocus != 0 &&
                   Equals(focus.get_accRole(0), (int)legacy.CurrentRole) &&
                   NativeWindowLocalEditor.MatchesPeer(current, focus, out point);
        }

        internal IntPtr ProviderHandle { get { return provider.Handle; } }

        internal bool Contains(IntPtr receiver)
        {
            return receiver != IntPtr.Zero && Native.Inside(provider.Handle, receiver);
        }

        // A tabbed editor can leave keyboard focus on the previous document.
        // The visible document is the window's current input surface.
        internal bool OwnsOtherFocus(NativeReadStore source, IntPtr receiver, Request r)
        {
            if (receiver == IntPtr.Zero || receiver == frame.Handle || Contains(receiver)) return false;
            try
            {
                var surface = UiaElement.FromHandle(frame.Handle);
                if (surface == null) return false;
                var query = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                    AutomationElement.ControlTypeProperty.Id, ControlType.Document.Id));
                var all = UiaClient.Call(() => surface.Native.FindAll((UIA.TreeScope)4, query));
                foreach (var doc in UiaClient.Elements(all))
                {
                    r.Check();
                    var handle = source.NativeHandle(doc, r);
                    if (handle == IntPtr.Zero || handle == frame.Handle || handle == provider.Handle) continue;
                    if (Native.Inside(handle, receiver)) return true;
                }
            }
            catch (COMException) { r.Check(); }
            catch (ElementNotAvailableException) { r.Check(); }
            return false;
        }

        internal bool NeedsFocus(NativeReadStore source, Request r)
        {
            var focus = NativeWindowKeyboardFocus.Resolve(frame.Handle);
            if (OwnsOtherFocus(source, focus, r)) return true;
            if (focus != IntPtr.Zero && focus != frame.Handle && Contains(focus)) return false;
            if (document.Native.CurrentHasKeyboardFocus != 0) return false;
            try
            {
                // A tab switch can leave the previous editor as the focused
                // element even when that document is no longer in the window tree.
                var focused = UiaElement.FocusedElement;
                for (int n = 0; focused != null && n < 8; n++, focused = UiaClient.Parent(focused))
                {
                    r.Check();
                    if (focused.Native.CurrentControlType != ControlType.Document.Id) continue;
                    var handle = source.NativeHandle(focused, r);
                    if (handle == provider.Handle) return false;
                    return handle != IntPtr.Zero && Native.PID(handle) == frame.Pid;
                }
            }
            catch (COMException) { r.Check(); }
            catch (ElementNotAvailableException) { r.Check(); }
            return false;
        }

        internal void Focus(Request r)
        {
            r.Check();
            provider.Validate();
            document.SetFocus();
            double until = Math.Min(r.Deadline, Wire.Now + 500);
            while (Wire.Now < until)
            {
                var focus = NativeWindowKeyboardFocus.Sample(frame.Handle);
                if (Contains(focus) || document.Native.CurrentHasKeyboardFocus != 0) return;
                r.Wait(10);
            }
            throw new Failure("input_unavailable", "the current document did not take keyboard focus");
        }

        internal static bool Reveal(Window frame, Request r)
        {
            if (frame == null) return false;
            if (Native.IsWindowVisible(frame.Handle) && !Native.IsIconic(frame.Handle)) return false;
            r.Check();
            // Restoring, rebinding and sending need more than the last moments of
            // the request. Fail before the restore rather than leave the window
            // changed by a request that cannot send. Input to the concealed
            // binding would reach the previous editor.
            if (Wire.Now + 250 >= r.Deadline)
                throw new Failure("deadline_exceeded",
                                  "too little time remains to restore the concealed window before input; nothing was changed or sent");
            frame.Validate();
            r.Effect = true;
            if (!Native.ShowWindowAsync(frame.Handle, 4)) // SW_SHOWNOACTIVATE
                throw new Failure("input_unavailable", "the concealed window did not accept a background restore");
            double until = Math.Min(r.Deadline, Wire.Now + 1000);
            while ((!Native.IsWindowVisible(frame.Handle) || Native.IsIconic(frame.Handle)) && Wire.Now < until)
            {
                r.Wait(20);
                frame.Validate();
            }
            if (!Native.IsWindowVisible(frame.Handle) || Native.IsIconic(frame.Handle))
                throw new Failure("input_unavailable", "the concealed window did not become visible for keyboard input");
            return true;
        }

        internal bool Active { get { return active; } }

        // A windowless editor's MSAA focus can lag a completed action.
        // A provider-local hit test asks the renderer to update its tree.
        // Its immediate answer may itself be cached. Never turn that
        // answer or this point into a target, and never hit the desktop.
        object RequestUpdate(Request r)
        {
            r.Check();
            try { return RequestUpdate(); }
            catch (COMException) { r.Check(); return null; }
            catch (ElementNotAvailableException) { r.Check(); return null; }
        }

        object RequestUpdate()
        {
            if (providerClient == null)
                providerClient = NativeAccessibleReference.Client(provider.Handle);
            if (providerClient == null) return null;
            var rect = (edit ?? document).Native.CurrentBoundingRectangle;
            if (rect.right <= rect.left || rect.bottom <= rect.top)
                rect = document.Native.CurrentBoundingRectangle;
            if (rect.right <= rect.left || rect.bottom <= rect.top) return null;
            return providerClient.accHitTest(rect.left + (rect.right - rect.left) / 2,
                                      rect.top + (rect.bottom - rect.top) / 2);
        }

        internal void Check(bool inspect, Request r)
        {
            r.Check();
            provider.Validate();
            if (inspect && (String.IsNullOrEmpty(identity) || NativeReadStore.Runtime(document) != identity ||
                            !Visible(document) || store.NativeHandle(document, r) != provider.Handle))
                throw new Failure("stale_target", "the original embedded document changed");
            if (active && Native.Focus(frame.Handle) != frame.Handle)
                throw new Failure("input_unavailable", "the document lost its local keyboard receiver");
            if (edit != null)
            {
                if (editIdentity != NativeReadStore.Runtime(edit) ||
                    inspect && store.NativeHandle(edit, r) != provider.Handle)
                    throw new Failure("stale_target", "the document editor changed");
                if (established && edit.Native.CurrentHasKeyboardFocus == 0)
                    throw new Failure("input_unavailable", "the original document editor lost focus");
            }
        }

        bool CanReadText()
        {
            if (selection == null ||
                edit.GetCurrentPropertyValue(AutomationElement.IsPasswordProperty, true) as bool? != false ||
                (selection.CurrentState & 0x20000000) != 0) return false;
            if (liveRegion == null) return true;
            var state = liveRegion.get_accState(0);
            return state is int && ((int)state & 0x20000000) == 0;
        }

        int? Length()
        {
            // Value length is only a scheduling hint. Masked or filtered
            // input can keep the same length. Never read protected text.
            try
            {
                if (!CanReadText()) return null;
                // A writable Group can retain an empty cached UIA value
                // while the focused MSAA peer already exposes the edit.
                var value = liveRegion == null ? selection.CurrentValue : liveRegion.get_accValue(0);
                return value == null ? (int?)null : value.Length;
            }
            catch (COMException) { return null; }
            catch (ElementNotAvailableException) { return null; }
        }

        internal Func<bool> ObservePaste(Request r)
        {
            // A frame's synchronous reply need not cover its renderer.
            // Never reread the paste text, replay the chord or report
            // consumption on the strength of an unchanged length.
            int? before = Length();
            return () => {
                int? current;
                double until = Math.Min(r.Deadline, Wire.Now + 2000);
                do
                {
                    RequestUpdate(r);
                    current = Length();
                    if (before.HasValue && current.HasValue && current != before) return true;
                    if (Wire.Now + 10 >= until) break;
                    r.Wait(10);
                } while (Wire.Now < until);
                // The paste handler can consume input without exposing
                // its value. Keep the acknowledged dispatch unconfirmed.
                return false;
            };
        }

        UiaTextPattern EditorText()
        {
            object pattern;
            return edit.TryGetCurrentPattern(TextPattern.Pattern, out pattern) ? (UiaTextPattern)pattern : null;
        }

        UiaTextRange RequireRange(Request r)
        {
            Check(true, r);
            // A focus proxy's TextPattern can describe a label rather
            // than the editable document. Use the editor's keyboard instead.
            var pattern = Visible(edit) ? EditorText() : null;
            var value = pattern == null ? null : pattern.DocumentRange;
            if (value == null)
                throw new Failure("input_unavailable", "the document editor does not expose its own text range");
            return value;
        }

        internal void SelectAll(Request r, Action entering)
        {
            // Prefer the editor's own range. The caller can use its local
            // keyboard if the optional provider cannot select that range.
            var value = RequireRange(r);
            entering();
            value.Select();
            Native.NoteVisualInput();
        }

        bool Covers(UiaTextRange selected, UiaTextRange range, Request r)
        {
            if (selected == null || range == null ||
                selected.CompareEndpoints(TextPatternRangeEndpoint.Start, range, TextPatternRangeEndpoint.Start) != 0)
                return false;
            int end = selected.CompareEndpoints(TextPatternRangeEndpoint.End, range, TextPatternRangeEndpoint.End);
            if (end <= 0) return end == 0;
            // A provider can represent "after the last character" at a
            // second tree position. Only tolerate an empty suffix fully
            // inside this editor. The endpoint difference is not a length.
            var suffix = selected.Clone();
            suffix.MoveEndpointByRange(TextPatternRangeEndpoint.Start, range, TextPatternRangeEndpoint.End);
            var owner = suffix.EnclosingElement();
            for (int n = 0; owner != null && n < 128; n++, owner = UiaClient.Parent(owner))
            {
                r.Check();
                if (NativeReadStore.Runtime(owner) == editIdentity)
                    return CanReadText() && suffix.GetText(1) == "" && suffix.GetChildren().Length == 0;
            }
            return false;
        }

        internal void RequireFullSelection(Request r)
        {
            // A renderer can publish the full range before the selection
            // change handler moves focus or collapses the selection. Do not
            // send the first character (or Delete) on that first snapshot.
            // A collapsed selection spans an empty value. Some providers
            // expose a placeholder as their DocumentRange in this case.
            if (Length() == 0 && selection != null && selection.CurrentRole == 0x2a)
            {
                Check(true, r);
                return;
            }
            double until = Math.Min(r.Deadline, Wire.Now + 1500);
            NativeDocumentRefresh refresh = null;
            do
            {
                var center = RequestUpdate(r);
                Check(false, r);
                var pattern = EditorText();
                if (pattern == null) break;
                var range = pattern.DocumentRange;
                var selected = pattern.GetSelection();
                bool full = selected != null && selected.Length == 1 && Covers(selected[0], range, r);
                if (full)
                {
                    if (refresh == null)
                        refresh = new NativeDocumentRefresh(providerClient, document, edit, (int)selection.CurrentRole);
                    if (providerClient == null || refresh.Advanced(center))
                    {
                        Check(true, r);
                        return;
                    }
                }
                else if (refresh != null) break;
                if (Wire.Now + 5 >= until) break;
                r.Wait(5);
            } while (Wire.Now < until);
            throw new Failure("input_unavailable", "the original document editor did not retain its full selection");
        }

        bool? Selected()
        {
            try
            {
                var pattern = EditorText();
                if (pattern == null) return null;
                var ranges = pattern.GetSelection();
                if (ranges == null || ranges.Length != 1 || ranges[0] == null) return null;
                return ranges[0].CompareEndpoints(TextPatternRangeEndpoint.Start, ranges[0],
                                                  TextPatternRangeEndpoint.End) != 0;
            }
            catch (COMException) { return null; }
            catch (ElementNotAvailableException) { return null; }
        }

        internal Action ObserveEdit(Request r, bool final)
        {
            if (selection == null) return null;
            int? before = Length();
            if (final)
            {
                // Request a fresh renderer snapshot for the next read. The
                // last character may close or replace the editor. It has
                // already been accepted, so never require a live peer here.
                return () => {
                    double until = Math.Min(r.Deadline - 100, Wire.Now + 120);
                    while (Wire.Now < until)
                    {
                        RequestUpdate(r);
                        if (!before.HasValue || Length() != before || Wire.Now + 5 >= until) return;
                        r.Wait(5);
                    }
                };
            }
            if (!Visible(edit)) return () => { RequestUpdate(r); Check(false, r); };
            bool replacing = before > 0 && Selected() == true;
            return () => {
                // A synchronous frame reply can precede a renderer's entire
                // input handler, including a redirect to another editor.
                // Replacing a selection can collapse it at equal length.
                // Neither an unavailable reading nor an unchanged length is
                // evidence of an edit. A filter may leave both unchanged.
                // Look for renewed provider activity in that case. Time
                // alone cannot establish that the editor is still current.
                double start = Wire.Now;
                double until = Math.Min(r.Deadline, start + 2500);
                NativeDocumentRefresh refresh = null;
                do
                {
                    var center = RequestUpdate(r);
                    Check(false, r);
                    int? current = before.HasValue ? Length() : null;
                    if (current.HasValue && current != before || replacing && Selected() == false ||
                        refresh != null && providerClient != null && refresh.Advanced(center))
                    {
                        Check(false, r);
                        return;
                    }
                    if (refresh == null && (!before.HasValue || Wire.Now >= start + 45))
                        refresh = new NativeDocumentRefresh(providerClient, document, edit, (int)selection.CurrentRole);
                    int delay = Wire.Now - start < 100 ? 3 : 10;
                    if (Wire.Now + delay >= until) break;
                    r.Wait(delay);
                } while (Wire.Now < until);
                Check(false, r);
                throw new InputObservationUnavailable("the editor did not report progress after the last character" +
                    " and the provider did not refresh.");
            };
        }

        internal void Activated(bool writing, NativeWindowKey key, Request r, DirectedInputClient pair, Action<string> entering)
        {
            active = true;
            Check(true, r);
            bool addressed = edit != null;
            // The original frame can handle an App shortcut even when its
            // active branch is not an editor. Ctrl+V only carries an SDK
            // payload for paste(text). Keep Element identity checks below.
            if (key != null && key.TemporaryPaste) writing = true;
            if (!addressed && !writing) return;
            if (addressed)
            {
                // An earlier call may already have left this editor focused.
                // Confirm the live document branch before skipping TAKEFOCUS.
                // A cached UIA flag alone cannot identify the receiver.
                if (edit.Native.CurrentHasKeyboardFocus != 0 && EstablishEditor(r)) return;
                pair.CheckActivation();
                entering("LegacyIAccessible.Select");
                selection.Select(1); // SELFLAG_TAKEFOCUS, no text selection
                Check(true, r);
            }
            try
            {
                if (EstablishEditor(r)) return;
            }
            catch (COMException) { if (addressed || edit != null) throw; }
            catch (ElementNotAvailableException) { if (addressed || edit != null) throw; }
            catch (Failure error)
            {
                if (addressed || edit != null || error.Code != "input_unavailable") throw;
            }
            if (addressed || edit != null)
            {
                Check(true, r);
                if (RetainedFocus(r)) { established = true; return; }
                throw new Failure("input_unavailable", "the original document editor did not retain local focus; no keyboard input was sent");
            }

            // A custom App receiver can consume characters without exposing
            // an MSAA text peer. Retain a UIA focus identity if available,
            // without inventing a selection or claiming an observed edit.
            Check(true, r);
            try
            {
                var current = FocusedPeer(r);
                if (current == null) return;
                // Bind the actual focus peer even if its value cannot be
                // set through UIA. Only the application knows its handlers.
                editIdentity = NativeReadStore.Runtime(current);
                if (String.IsNullOrEmpty(editIdentity)) return;
                edit = current;
                established = true;
            }
            catch (COMException) { r.Check(); }
            catch (ElementNotAvailableException) { r.Check(); }
        }

        bool EstablishEditor(Request r)
        {
            // An App click can have changed the active editor while
            // the provider still reports the previous DOM focus.
            RequestUpdate(r);
            if (edit != null && !Visible(edit) && RetainedFocus(r))
            {
                established = true;
                return true;
            }
            // A remembered frame alone will acknowledge undelivered
            // characters. Ask the frame which branch is actually active.
            // This is never evidence of a particular Element's identity.
            var client = NativeAccessibleReference.Client(frame.Handle);
            var until = Math.Min(r.Deadline, Wire.Now + 300);
            bool seen = false;
            while (client != null)
            {
                Check(false, r);
                RequestUpdate(r);
                bool matched = false;
                var branch = client.accFocus as UIA.IAccessible;
                if (branch != null && Equals(branch.get_accRole(0), 0x0f)) // ROLE_SYSTEM_DOCUMENT
                {
                    var editor = branch.accFocus as UIA.IAccessible;
                    if (editor != null && PinFocusedEdit(editor, r))
                    {
                        if (seen)
                        {
                            if (selection.CurrentRole == 0x14) liveRegion = editor;
                            established = true;
                            return true;
                        }
                        matched = true;
                    }
                }
                seen = matched;
                if (Wire.Now + 10 >= until) break;
                r.Wait(10);
            }
            return false;
        }
    }
}
