// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Automation;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeWindowsPointer
    {
        sealed partial class ClientPoint
        {
            UiaElement capturedControl;
            string capturedIdentity, capturedDocument;
            Window capturedSource;
            bool CommandSource(IntPtr handle)
            {
                if (handle == IntPtr.Zero || !Native.IsWindow(handle)) return false;
                if (capturedSource != null)
                {
                    capturedSource.Validate();
                    if (capturedSource.Handle != handle) return false;
                }
                return Native.PID(handle) == receiver.Pid;
            }

            // An embedded document may expose the HWNDs of its off-screen
            // providers, not descendants of the visible input HWND. Query
            // from the actual surface each time. The enclosing shell can
            // expose a second document at the same point. Require a unique
            // visible document on the control's own provider HWND.
            UiaElement DocumentAt(UiaElement surface, IntPtr provider, NativePointerPoint point, Request r)
            {
                var condition = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                    AutomationElement.ControlTypeProperty.Id, ControlType.Document.Id));
                var cache = UiaClient.Cache(new[] {
                    AutomationElement.BoundingRectangleProperty.Id, AutomationElement.IsOffscreenProperty.Id
                });
                var documents = UiaClient.Call(() => surface.Native.FindAllBuildCache((UIA.TreeScope)4, condition, cache));
                UiaElement result = null;
                foreach (var document in UiaClient.Elements(documents))
                {
                    r.Check();
                    if (!Covers(document, point) || source.windows.NativeHandle(document, r) != provider) continue;
                    if (result != null) return null;
                    result = document;
                }
                return result;
            }

            // A blank editable region has a single caret destination. Once
            // it contains text its default action cannot place the caret at a
            // requested pixel. Require the original document's own MSAA hit,
            // in addition to the UIA path, before using its advertised action.
            NativeCapturedAction EmptyEditor(UiaElement editor, IntPtr provider, Request r)
            {
                if (editor.Native.CurrentIsPassword != 0 || editor.Native.CurrentIsKeyboardFocusable == 0)
                    return null;
                bool group = editor.Native.CurrentControlType == ControlType.Group.Id;
                if (group)
                {
                    if (!NativeWindowDocument.WritableGroup(editor, r)) return null;
                }
                else
                {
                    object raw;
                    if (!editor.TryGetCurrentPattern(ValuePattern.Pattern, out raw)) return null;
                    var value = (UIA.IUIAutomationValuePattern)raw;
                    if (value.CurrentIsReadOnly != 0 || value.CurrentValue != "") return null;
                }
                var client = NativeAccessibleReference.Client(provider);
                if (client == null) return null;
                var hit = client.accHitTest(location.X, location.Y) as UIA.IAccessible;
                NativePointerPoint center;
                if (hit == null || !Equals(hit.get_accRole(0), group ? 0x14 : 0x2a) ||
                    !NativeWindowLocalEditor.MatchesPeer(editor, hit, out center) ||
                    String.IsNullOrWhiteSpace(hit.get_accDefaultAction(0))) return null;
                // UIA can still report an empty group after text is inserted.
                // Use the live document hit, not its label or a cached range.
                if (group && (hit.accChildCount != 0 || hit.get_accValue(0) != "")) return null;
                r.Check();
                return new NativeCapturedAction(NativeCapturedAction.EmptyEditor, () => {
                    hit.accDoDefaultAction(0);
                    Native.NoteVisualInput();
                }, entering => PrepareEditorClick(editor, provider, r, entering));
            }

            void PrepareEditorClick(UiaElement editor, IntPtr provider, Request r, Action<string> entering)
            {
                // An inactive renderer may acknowledge its default action
                // while leaving the editor outside the local focus chain.
                if (receiver.Handle != root.Handle || !DirectedActivation.CanPrepare(root)) return;
                var document = NativeWindowDocument.ForEditor(source.windows, root, editor, capturedIdentity, provider, r);
                if (document == null) return;
                var activation = new DirectedInputClient(source.pair, (string)target["surface"], root, root);
                try
                {
                    activation.Activate(null, r, () => entering("WM_ACTIVATE"));
                    if (activation.Repositioned) entering("SetWindowPos");
                    document.Activated(false, null, r, activation, entering);
                }
                finally
                {
                    if (!activation.Cancel(r))
                        throw new Failure("execution_unknown", "the click preparation did not release its queue");
                }
            }

            static NativeCapturedAction InvokeButton(UiaElement button)
            {
                object raw;
                var patterns = button.GetSupportedPatterns().Select(p => p.Id);
                if (patterns.Any(id => id == TogglePattern.Pattern.Id || id == SelectionItemPattern.Pattern.Id ||
                    id == ExpandCollapsePattern.Pattern.Id) || !button.TryGetCurrentPattern(InvokePattern.Pattern, out raw))
                    return null;
                var invoke = (UIA.IUIAutomationInvokePattern)raw;
                return new NativeCapturedAction("Invoke.Invoke", () => { invoke.Invoke(); Native.NoteVisualInput(); });
            }

            // WindowFromPoint sees the foreground occluder. Query the popup
            // that supplied the pixels, even if the receiving child HWND
            // and the provider's parent HWND are different.
            UiaElement popupItem;
            string popupIdentity;
            NativeCapturedAction PopupAction(Request r)
            {
                var popup = NativeReadStore.PopupRoot(root);
                if (popup == null) return null;
                var condition = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                    AutomationElement.ControlTypeProperty.Id, ControlType.MenuItem.Id));
                var cache = UiaClient.Cache(new[] {
                    AutomationElement.BoundingRectangleProperty.Id, AutomationElement.IsOffscreenProperty.Id
                });
                var items = UiaClient.Call(() => popup.Native.FindAllBuildCache((UIA.TreeScope)4, condition, cache));
                r.Check();
                UiaElement hit = null;
                foreach (var item in UiaClient.Elements(items))
                {
                    r.Check();
                    if (!Covers(item, location)) continue;
                    if (hit != null && UiaClient.Call(() => UiaClient.Current.CompareElements(hit.Native, item.Native)) == 0)
                        return null;
                    hit = item;
                }
                if (hit == null || hit.Native.CurrentIsEnabled == 0 || NativeMenuBarHit.UsesDesktopKeys(root.Handle, hit, r))
                    return null;
                string identity = NativeReadStore.Runtime(hit);
                if (String.IsNullOrEmpty(identity) || popupItem != null && (identity != popupIdentity ||
                    UiaClient.Call(() => UiaClient.Current.CompareElements(popupItem.Native, hit.Native)) == 0))
                    return null;
                var action = MenuAction(hit);
                if (action == null) return null;
                popupItem = hit;
                popupIdentity = identity;
                return action;
            }

            static NativeCapturedAction MenuAction(UiaElement hit)
            {
                object pattern;
                if (hit.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out pattern))
                {
                    var expand = (UIA.IUIAutomationExpandCollapsePattern)pattern;
                    var state = (ExpandCollapseState)expand.CurrentExpandCollapseState;
                    if (state == ExpandCollapseState.Collapsed)
                        return new NativeCapturedAction("ExpandCollapse.Expand",
                            () => { expand.Expand(); Native.NoteVisualInput(); }, menuItem: true);
                    if (state != ExpandCollapseState.LeafNode) return null;
                }
                if (!hit.TryGetCurrentPattern(InvokePattern.Pattern, out pattern)) return null;
                var invoke = (UIA.IUIAutomationInvokePattern)pattern;
                return new NativeCapturedAction("Invoke.Invoke",
                    () => { invoke.Invoke(); Native.NoteVisualInput(); }, menuItem: true);
            }

            // A single HWND can present many independent logical controls.
            // Never shift an image point or follow a replacement after inspection.
            NativeCapturedAction SharedAction(Request r, bool embedded, NativeNodeRecord requested)
            {
                var host = UiaElement.FromHandle(receiver.Handle);
                if (host == null) return null;
                if (embedded && capturedControl == null)
                    NativeAccessibleReference.RequestDocument(receiver, host, r, r.Deadline);
                var condition = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                    AutomationElement.ControlTypeProperty.Id, ControlType.Button.Id));
                if (embedded)
                {
                    var edit = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                        AutomationElement.ControlTypeProperty.Id, ControlType.Edit.Id));
                    condition = UiaClient.Call(() => UiaClient.Current.CreateOrCondition(condition, edit));
                    var group = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                        AutomationElement.ControlTypeProperty.Id, ControlType.Group.Id));
                    var text = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                        AutomationElement.IsTextPatternAvailableProperty.Id, true));
                    var region = UiaClient.Call(() => UiaClient.Current.CreateAndCondition(group, text));
                    condition = UiaClient.Call(() => UiaClient.Current.CreateOrCondition(condition, region));
                }
                var cache = UiaClient.Cache(new[] {
                    AutomationElement.BoundingRectangleProperty.Id, AutomationElement.IsOffscreenProperty.Id
                });
                // A native button can own the receiving HWND itself. Include
                // that node in the same uniqueness check as child buttons.
                const UIA.TreeScope subtree = (UIA.TreeScope)(1 | 4); // Element | Descendants
                var elements = UiaClient.Call(() => host.Native.FindAllBuildCache(subtree, condition, cache));
                r.Check();
                UiaElement control = null, groupCandidate = null;
                bool multipleGroups = false;
                foreach (var candidate in UiaClient.Elements(elements))
                {
                    r.Check();
                    if (!Covers(candidate, location)) continue;
                    // A text-bearing group can wrap an independent button or
                    // edit. Only consider it if no such control was hit.
                    if (embedded && candidate.Native.CurrentControlType == ControlType.Group.Id)
                    {
                        if (candidate.Native.CurrentIsKeyboardFocusable == 0) continue;
                        if (groupCandidate != null) multipleGroups = true;
                        groupCandidate = candidate;
                        continue;
                    }
                    if (control != null) return null;
                    control = candidate;
                }
                if (control == null && !multipleGroups) control = groupCandidate;
                if (control == null || control.Native.CurrentIsEnabled == 0) return null;
                var handle = source.windows.NativeHandle(control, r);
                if (!CommandSource(handle)) return null;
                var branch = handle == receiver.Handle ? host : DocumentAt(host, handle, location, r);
                if (branch == null) return null;
                var document = NativeReadStore.Runtime(branch);
                var identity = NativeReadStore.Runtime(control);
                if (requested != null && (requested.Runtime != identity ||
                    UiaClient.Call(() => UiaClient.Current.CompareElements(requested.Element.Native, control.Native)) == 0))
                    return null;
                if (capturedControl != null && (document != capturedDocument || identity != capturedIdentity ||
                    UiaClient.Call(() => UiaClient.Current.CompareElements(capturedControl.Native, control.Native)) == 0))
                    return null;
                // The receiver itself has no parent edge inside this subtree.
                // Covers() and the window-local hit already checked its point.
                bool self = handle == receiver.Handle && !String.IsNullOrEmpty(identity) && identity == document &&
                    UiaClient.Call(() => UiaClient.Current.CompareElements(host.Native, control.Native)) != 0;
                if (!self && !LocalElementHit(control, identity, branch, location, r)) return null;
                var action = control.Native.CurrentControlType == ControlType.Button.Id
                    ? InvokeButton(control) : embedded && handle != receiver.Handle &&
                        NativeWindowDocument.EditorRole(control) ? EmptyEditor(control, handle, r) : null;
                if (action == null) return null;
                r.Check();
                capturedSource = capturedSource ?? new Window { Handle = handle, Pid = receiver.Pid,
                    Started = receiver.Started, Generation = Native.Generation(handle) };
                capturedSource.Validate();
                capturedDocument = document;
                capturedControl = control;
                capturedIdentity = identity;
                return action;
            }
        }

        // A desktop hit from a covering process cannot resolve a virtual child.
        // Walk the retained branch up to the receiving HWND. At every level
        // corroborate it with that parent's *current* children and clipping.
        // No caption, application name or cached element ordinal participates.
        internal static bool LocalElementHit(UiaElement element, string identity, UiaElement owner, NativePointerPoint point, Request r)
        {
            bool otherAction;
            return LocalElementHit(element, identity, owner, ref point, null, r, false, out otherAction) == true;
        }

        static bool? LocalElementHit(UiaElement element, string identity, UiaElement owner,
                                     ref NativePointerPoint point, IEnumerable<NativePointerPoint> alternatives, Request r,
                                    bool editorSurface, out bool otherAction)
        {
            otherAction = false;
            if (owner == null || String.IsNullOrEmpty(identity)) return null;
            var primary = point;
            var candidates = new List<NativePointerPoint> { primary };
            // Keep a conflict even if a later optional tree read fails.
            Func<bool?> incomplete = () => candidates.Contains(primary) ? (bool?)null : false;
            if (alternatives != null) candidates.AddRange(alternatives);
            try
            {
                string host = NativeReadStore.Runtime(owner);
                if (String.IsNullOrEmpty(host)) return incomplete();
                string branch = identity;
                var child = element;
                var seen = new HashSet<string>();
                var cache = UiaClient.Cache(new[] {
                    AutomationElement.RuntimeIdProperty.Id, AutomationElement.BoundingRectangleProperty.Id,
                    AutomationElement.IsOffscreenProperty.Id, AutomationElement.ControlTypeProperty.Id,
                    AutomationElement.IsKeyboardFocusableProperty.Id
                }.Concat(hitActionProperties).Distinct(), true);
                for (int depth = 0; depth < 48 && seen.Add(branch); depth++)
                {
                    r.Check();
                    var parent = UiaClient.Parent(child);
                    if (parent == null) return incomplete();
                    var siblings = parent.Snapshot(cache).CachedChildren;
                    UiaElement found = null;
                    bool tabContent = false;
                    foreach (var sibling in siblings)
                    {
                        r.Check();
                        // A selected tab can own its page in the automation
                        // tree even though its rectangle is just the header.
                        bool tab = depth > 0 &&
                            Equals(sibling.GetCachedPropertyValue(AutomationElement.ControlTypeProperty, true), ControlType.TabItem) &&
                            !Equals(sibling.GetCachedPropertyValue(AutomationElement.IsOffscreenProperty, true), true);
                        if (!tab && !candidates.Any(p => Covers(sibling, p))) continue;
                        var id = sibling.GetCachedPropertyValue(AutomationElement.RuntimeIdProperty) as int[];
                        string runtime = id == null ? NativeReadStore.Runtime(sibling) : String.Join(".", id);
                        if (runtime == branch)
                        {
                            if (found != null) return false;
                            found = sibling;
                            tabContent = tab &&
                                Equals(sibling.GetCurrentPropertyValue(SelectionItemPattern.IsSelectedProperty, true), true);
                        }
                        else if (CompetingControl(sibling))
                        {
                            // A container overlapping the branch is weak
                            // evidence. A distinct direct peer with its own
                            // action at this point is a different recipient.
                            if (depth == 0 && !String.IsNullOrEmpty(runtime) && Covers(sibling, primary) &&
                                NativeUiaActions.HasCachedActivationPattern(sibling))
                                otherAction = true;
                            candidates.RemoveAll(p => Covers(sibling, p));
                        }
                    }
                    if (found == null) return incomplete();
                    if (!tabContent) candidates.RemoveAll(p => !Covers(found, p));
                    if (candidates.Count == 0) return false;
                    if (depth == 0 && editorSurface)
                        editorSurface = Equals(found.GetCachedPropertyValue(AutomationElement.ControlTypeProperty, true),
                                               ControlType.Edit);
                    branch = NativeReadStore.Runtime(parent);
                    if (branch == host)
                    {
                        // A label or icon inside a button belongs to the button.
                        // A nested independent control has its own gesture.
                        var children = element.Snapshot(cache).CachedChildren;
                        foreach (var nested in children)
                        {
                            r.Check();
                            if (!candidates.Any(p => Covers(nested, p))) continue;
                            // A text viewport in the raw tree can be layout
                            // only. Its scrollbars and buttons still own their
                            // points. Wheel gestures have separate ownership.
                            if (editorSurface && EditorLayoutPane(nested))
                            {
                                foreach (var part in nested.Snapshot(cache).CachedChildren)
                                {
                                    r.Check();
                                    if (CompetingControl(part)) candidates.RemoveAll(p => Covers(part, p));
                                }
                            }
                            else if (CompetingControl(nested))
                            {
                                if (Covers(nested, primary) && NativeUiaActions.HasCachedActivationPattern(nested))
                                    otherAction = true;
                                candidates.RemoveAll(p => Covers(nested, p));
                            }
                        }
                        if (candidates.Count == 0) return false;
                        point = candidates[0];
                        return true;
                    }
                    if (String.IsNullOrEmpty(branch)) return incomplete();
                    child = parent;
                }
                return incomplete();
            }
            catch (COMException) { r.Check(); return incomplete(); }
            catch (ElementNotAvailableException) { r.Check(); return incomplete(); }
            catch (InvalidOperationException) { r.Check(); return incomplete(); }
        }

        static bool EditorLayoutPane(UiaElement item)
        {
            return Equals(item.GetCachedPropertyValue(AutomationElement.ControlTypeProperty, true), ControlType.Pane) &&
                Equals(item.GetCachedPropertyValue(AutomationElement.IsKeyboardFocusableProperty, true), false) &&
                !NativeUiaActions.HasCachedActivationPattern(item) &&
                item.Native.CurrentIsControlElement == 0 && item.Native.CurrentNativeWindowHandle == IntPtr.Zero;
        }

        static bool Covers(UiaElement item, NativePointerPoint point)
        {
            if (Equals(item.GetCachedPropertyValue(AutomationElement.IsOffscreenProperty, true), true)) return false;
            object raw = item.GetCachedPropertyValue(AutomationElement.BoundingRectangleProperty, true);
            if (!(raw is Rect)) return false;
            var box = (Rect)raw;
            return !box.IsEmpty && point.X >= box.Left && point.X < box.Right &&
                point.Y >= box.Top && point.Y < box.Bottom;
        }

        static bool CompetingControl(UiaElement item)
        {
            var role = item.GetCachedPropertyValue(AutomationElement.ControlTypeProperty, true) as ControlType;
            return role == ControlType.Window || role == ControlType.Pane || role == ControlType.Menu ||
                role == ControlType.Custom ||
                Equals(item.GetCachedPropertyValue(AutomationElement.IsKeyboardFocusableProperty, true), true) ||
                NativeElementHit.IndependentControl(role == null ? null : role.ProgrammaticName,
                                                    () => NativeUiaActions.HasCachedActivationPattern(item));
        }
    }
}
