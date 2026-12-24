// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using UIA = NativeUIA;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Threading;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    internal static class NativeUiaActions
    {
        internal static readonly AutomationProperty[] ActivationProperties = {
            AutomationElement.IsInvokePatternAvailableProperty, AutomationElement.IsTogglePatternAvailableProperty,
            AutomationElement.IsSelectionItemPatternAvailableProperty, AutomationElement.IsExpandCollapsePatternAvailableProperty
        };

        internal static bool HasCachedActivationPattern(UiaElement element)
        {
            return ActivationProperties.Any(property => element.GetCachedPropertyValue(property, true) as bool? == true);
        }

        internal static readonly Dictionary<string, AutomationPattern> Patterns =
            new Dictionary<string, AutomationPattern> {
                { "Invoke.Invoke", InvokePattern.Pattern },
                { "Toggle.Toggle", TogglePattern.Pattern },
                { "SelectionItem.Select", SelectionItemPattern.Pattern },
                { "SelectionItem.AddToSelection", SelectionItemPattern.Pattern },
                { "SelectionItem.RemoveFromSelection", SelectionItemPattern.Pattern },
                { "ExpandCollapse.Expand", ExpandCollapsePattern.Pattern },
                { "ExpandCollapse.Collapse", ExpandCollapsePattern.Pattern },
                { "ScrollItem.ScrollIntoView", ScrollItemPattern.Pattern },
                { "Window.Close", WindowPattern.Pattern }
            };
        internal static string[] Names(HashSet<int> supported)
        {
            return Patterns.Where(p => supported.Contains(p.Value.Id)).Select(p => p.Key).ToArray();
        }
    }

    internal sealed class NativeUiaBoundary
    {
        readonly NativeReadStore store;
        internal NativeUiaBoundary(NativeReadStore store)
        {
            this.store = store;
        }

        internal static object Property(UiaElement element, AutomationProperty property, Request r)
        {
            r.Check();
            var value = element.GetCurrentPropertyValue(property, true);
            r.Check();
            return ReferenceEquals(value, AutomationElement.NotSupported) ? null : value;
        }

        internal static string Label(UiaElement element, Request r)
        {
            try
            {
                return Property(element, AutomationElement.NameProperty, r) as string;
            }
            catch
            {
                r.Check();
                return null;
            } // A label is diagnostic, never input authority.
        }

        static bool OwnedBy(IntPtr candidate, IntPtr owner, Request r)
        {
            var seen = new HashSet<IntPtr>();
            var current = Native.GetWindow(candidate, 4);
            for (int n = 0; n < 64 && current != IntPtr.Zero && seen.Add(current); n++)
            {
                r.Check();
                if (current == owner)
                    return true;
                current = Native.GetWindow(current, 4);
            }

            return false;
        }

        internal static void SameWindow(NativeWindowRecord expected, NativeWindowRecord current, Request r)
        {
            expected.Native.Validate();
            if (!ReferenceEquals(expected, current))
                current.Native.Validate();
            r.Check();
            if (!ReferenceEquals(expected, current))
                throw new Failure(
                    "stale_target",
                    "the selected element's native interaction window changed during input preparation; no remaining input was sent");
        }

        NativeWindowRecord Modal(IntPtr handle, Request r)
        {
            var window = store.RetainWindow(handle, r, identifyApplication: false);
            object modal = null;
            try
            {
                modal = Property(UiaElement.FromHandle(handle), WindowPattern.IsModalProperty, r);
            }
            catch (Exception)
            {
                r.Check();
            } // Unknown modality is not a confirmed modal.

            if (!(modal is bool) || !(bool)modal)
                return null;
            window.Native.Validate();
            return window;
        }

        static void RequireInteraction(NativeWindowRecord observed, NativeWindowRecord interaction, Request r)
        {
            observed.Native.Validate();
            if (!ReferenceEquals(observed, interaction))
                interaction.Native.Validate();
            r.Check();
            if (!ReferenceEquals(observed, interaction) &&
                (!OwnedBy(interaction.Native.Handle, observed.Native.Handle, r) ||
                 !Native.IsWindowVisible(interaction.Native.Handle) || Native.IsIconic(interaction.Native.Handle)))
                throw new Failure("stale_target", "the selected element's owned modal interaction window changed");
        }

        NativeWindowRecord WindowBoundary(NativeWindowRecord window, NativeNodeRecord node, Request r,
                                          IntPtr nearest)
        {
            window.Native.Validate();
            r.Check();
            var interaction = window;
            var modals = new List<NativeWindowRecord>();
            if (node != null)
            {
                IntPtr host = nearest == IntPtr.Zero ? store.NativeHandle(node.Element, r) : nearest,
                       top = host == IntPtr.Zero ? IntPtr.Zero : Native.GetAncestor(host, 2);
                if (top != IntPtr.Zero && top != window.Native.Handle && !OwnedBy(top, window.Native.Handle, r) &&
                    Modal(top, r) != null)
                    throw new Failure(
                        "stale_target",
                        "the selected control's native modal host is outside its original working window");
            }

            foreach (var candidate in Native.Windows())
            {
                if (candidate == window.Native.Handle || !OwnedBy(candidate, window.Native.Handle, r))
                    continue;
                // Capture HWND lifetime before provider callbacks. A modal's
                // observation surface need not be its descendant's input host.
                var native = Modal(candidate, r);
                if (native == null)
                    continue;
                if (node == null)
                    throw new Failure("blocked_by_modal", "an owned native modal window blocks the selected control");
                if (!store.Within(node.Element, native, r))
                    throw new Failure("blocked_by_modal", "an owned native modal window blocks the selected control");
                // All blocking modals must contain this exact live element and
                // form one native owner chain. PID or tree order is not proof.
                if (OwnedBy(candidate, interaction.Native.Handle, r))
                    interaction = native;
                else if (!OwnedBy(interaction.Native.Handle, candidate, r))
                    throw new Failure("blocked_by_modal",
                                      "the selected control has no unique owned modal interaction window");
                modals.Add(native);
            }

            window.Native.Validate();
            r.Check();
            // Validate() immediately rechecks the original owner on the same
            // node after the modal queries. A distinct modal also needs its
            // own membership check.
            if (node != null && !ReferenceEquals(window, interaction) && !store.Within(node.Element, interaction, r))
                throw new Failure("stale_target", "the selected control left its native interaction window");
            foreach (var modal in modals)
            {
                modal.Native.Validate();
                if (!OwnedBy(modal.Native.Handle, window.Native.Handle, r) ||
                    !Native.IsWindowVisible(modal.Native.Handle))
                    throw new Failure("stale_target", "the owned modal window changed during input validation");
            }

            RequireInteraction(window, interaction, r);
            return interaction;
        }
        // QUERY-only explicit caller scope on the original retained node.
        // Each invocation owns fresh traversal state; it grants no durable input permission.
        internal void RequireWithin(NativeNodeRecord node, string[] within, NativeWindowRecord window, Request r)
        {

            if (within.Contains(node.Id))
                throw new Failure("invalid_request", "ancestor constraints must not include the selected control");
            var requiredAncestors = within.Select(id => store.Node(id, node.Surface, r)).ToList();
            if (requiredAncestors.Count != 0)
            {
                var current = UiaClient.Parent(node.Element);
                var visited = new HashSet<string>();
                for (int n = 0; n < 128 && current != null; n++)
                {
                    r.Check();
                    string key = NativeReadStore.Runtime(current);
                    if (!String.IsNullOrEmpty(key) && !visited.Add(key))
                        break;
                    // Missing RuntimeIds never compare equal. A live UIA
                    // comparison can still prove an explicit retained parent.
                    requiredAncestors.RemoveAll(parent =>
                        !String.IsNullOrEmpty(key) && !String.IsNullOrEmpty(parent.Runtime)
                        ? parent.Runtime == key
                        : UiaClient.Call(() => UiaClient.Current.CompareElements(
                            parent.Element.Native, current.Native)) != 0);
                    if (requiredAncestors.Count == 0)
                        break;
                    if (!store.Within(current, window, r))
                        break;
                    current = UiaClient.Parent(current);
                }

                if (requiredAncestors.Count != 0)
                    throw new Failure("stale_target", "the control left its observed ancestor scope");
            }
        }
        // A message can be addressed directly without walking unrelated UIA
        // trees. Preserve the original object and explicit ancestor constraints.
        internal NativeInputTargetIdentity Address(Dictionary<string, object> target, string[] within, Request r,
                                                   Action<IntPtr> nearest = null)
        {
            r.Check();
            if (!Native.Interactive(requireForeground: false))
                throw Failure.DesktopUnavailable(
                                  "native input requires the current unlocked interactive desktop");
            var identity = store.ValidateInputTarget(target, r, within.Length == 0 ? nearest : null);
            var window = identity.Window;
            if (window == null)
                throw new Failure("invalid_request", "native input needs an observed working window");
            if (target["node"] == null)
            {
                if (within.Length != 0)
                    throw new Failure("invalid_request", "window input cannot have element ancestors");
                return identity;
            }
            if (within.Length != 0)
                RequireWithin(identity.Node, within, window, r);
            return identity;
        }

        internal NativeWindowRecord Validate(Dictionary<string, object> target, string[] within, Request r)
        {
            // This host never survives an explicit ancestor query, another
            // validation, or the input it prepares.
            IntPtr nearest = IntPtr.Zero;
            var identity = Address(target, within, r, handle => nearest = handle);
            var window = identity.Window;
            var node = identity.Node;
            var interaction = WindowBoundary(window, node, r, nearest);
            if (node == null) return interaction;
            // Recheck the original identity and owner after provider callbacks.
            store.Validate(target, r);
            // Modal and final original-identity provider queries can reparent the
            // same live node. Recheck only explicit constraints, never the whole boundary.
            if (within.Length != 0)
                RequireWithin(node, within, window, r);
            RequireInteraction(window, interaction, r);
            r.Check();
            return interaction;
        }
    }
    internal sealed partial class NativeUiaObjects : INativeObjectProvider,
                                                     INativeExactActionObjectProvider,
                                                     INativeValueReplacementObjectProvider,
                                                     INativeClickObjectProvider,
                                                     INativeExpansionObjectProvider,
                                                     INativeDropDownCommit
    {

        readonly NativeReadStore store;
        readonly NativeUiaBoundary boundary;
        internal NativeUiaObjects(NativeReadStore store, Func<Dictionary<string, object>, Request, object> pair)
        {
            this.pair = pair;
            this.store = store;
            boundary = new NativeUiaBoundary(store);
        }

        public IDisposable Acquire(Request r)
        {
            return new NativeDesktopLease(r);
        }

        public NativeObjectState Read(Dictionary<string, object> target, string[] within, Request r)
        {
            return ReadState(target, within, r, false);
        }

        public NativeObjectState ReadAction(Dictionary<string, object> target, string[] within, string action,
                                           Request r)
        {
            if (action == "Window.Close" && target["node"] == null)
            {
                var addressed = boundary.Validate(target, within, r);
                return new NativeObjectState {
                    Native = addressed, Enabled = true, Role = "ControlType.Window",
                    ExactAction = new NativeExactActionEvidence(action, true)
                };
            }
            var window = store.Validate(target, r);
            if (window == null || target["node"] == null)
                throw new Failure("invalid_request", "object input needs an observed native element");
            var node = store.Node((string)target["node"], (string)target["surface"], r);
            var element = node.Element;
            bool systemMenu = false;
            var state = NativeExactActionObservation.Read(
                node, action,
                () =>
                {
                    AutomationPattern type;
                    object pattern;
                    if (!NativeUiaActions.Patterns.TryGetValue(action, out type) ||
                        !element.TryGetCurrentPattern(type, out pattern)) return false;
                    systemMenu = type != WindowPattern.Pattern && type != ScrollItemPattern.Pattern &&
                        NativeMenuBarHit.UsesDesktopKeys(window.Native.Handle, element, r);
                    return !systemMenu;
                },
                () => boundary.Validate(target, within, r), r);
            if (systemMenu) state.ActionUnavailable = NativeMenuBarHit.Unavailable;
            return state;
        }

        public NativeObjectState ReadValueReplacement(Dictionary<string, object> target, string[] within, Request r)
        {
            var window = store.Validate(target, r);
            if (window == null || target["node"] == null)
                throw new Failure("invalid_request", "object replacement needs an observed native element");
            var node = store.Node((string)target["node"], (string)target["surface"], r);
            var element = node.Element;
            var state = new NativeObjectState {
                Native = node,
                Enabled = NativeObjectValueObservation.Property(
                    () => NativeUiaBoundary.Property(element, AutomationElement.IsEnabledProperty, r), r) as bool?
            };
            object raw = null;
            bool? available = NativeObjectValueObservation.Property(
                () => element.TryGetCurrentPattern(ValuePattern.Pattern, out raw), r) as bool?;
            state.Replaceable = available == false ? (bool?)false : null;
            if (available == true)
            {
                var value = (UIA.IUIAutomationValuePattern)raw;
                NativeObjectValueObservation.Read(
                    state, () => value.CurrentIsReadOnly != 0,
                    () => NativeUiaBoundary.Property(element, AutomationElement.IsPasswordProperty, r),
                    () => value.CurrentValue, r);
            }
            // Capability and optional-value getters may execute provider code.
            // They cannot renew or replace the retained object/window/scope.
            var interaction = boundary.Validate(target, within, r);
            // A cell's ValuePattern can commit the row and detach its live
            // editor. During editing, replace the editor range in place.
            if (element.Accessible != null && element.Accessible.CellEditor(element) != null)
                state.Replaceable = false;
            else if (state.Replaceable == true || available == false)
                state.SelectionReplacement = OfferMultilineReplacement(target, within, node, interaction,
                                                                         available == true, r);
            return state;
        }

        // A checkbox may expose Invoke and Toggle together. Its own MSAA default
        // action identifies the click without guessing between those methods.
        const int LegacyPatternId = (int)UIA.UIA_PatternIds.UIA_LegacyIAccessiblePatternId;
        static readonly int[] ActivationPatterns = {
            InvokePattern.Pattern.Id, SelectionItemPattern.Pattern.Id, TogglePattern.Pattern.Id,
            ExpandCollapsePattern.Pattern.Id, LegacyPatternId
        };
        const int PushButtonRole = 0x2b; // ROLE_SYSTEM_PUSHBUTTON
        const int CheckButtonRole = 0x2c; // ROLE_SYSTEM_CHECKBUTTON
        static Action ButtonDefault(UiaElement element, Request r, bool checkbox)
        {
            r.Check();
            int expected = checkbox ? CheckButtonRole : PushButtonRole;
            // Prefer a verified button HWND's own accessible default action.
            // A framework identifier says nothing about that client address.
            var pattern = UiaClient.Call(() => element.Native.GetCurrentPattern(LegacyPatternId)) as UIA.IUIAutomationLegacyIAccessiblePattern;
            if (pattern == null || pattern.CurrentRole != expected || String.IsNullOrWhiteSpace(pattern.CurrentDefaultAction))
                return null;
            // The UIA legacy proxy can focus a sibling of the last editor before
            // clicking. Ask the checkbox's own HWND for its client accessibility object.
            // A virtual child sharing an HWND keeps its element-specific pattern.
            var hwnd = new IntPtr(element.Current.NativeWindowHandle);
            var peer = hwnd == IntPtr.Zero ? null : UiaElement.FromHandle(hwnd);
            if (peer != null && UiaClient.Call(() => UiaClient.Current.CompareElements(element.Native, peer.Native)) != 0)
            {
                var client = NativeAccessibleReference.Client(hwnd);
                if (client != null &&
                    Equals(client.get_accRole(0), expected) && !String.IsNullOrWhiteSpace(client.get_accDefaultAction(0)))
                {
                    r.Check();
                    return WithRepaint(() => client.accDoDefaultAction(0));
                }
            }
            r.Check();
            return checkbox ? WithRepaint(() => pattern.DoDefaultAction()) : null;
        }

        internal static Action CapturedCheckBox(IntPtr hwnd, Request r)
        {
            var element = UiaElement.FromHandle(hwnd);
            if (element == null || new IntPtr(element.Current.NativeWindowHandle) != hwnd ||
                !Equals(NativeUiaBoundary.Property(element, AutomationElement.ControlTypeProperty, r), ControlType.CheckBox) ||
                !Equals(NativeUiaBoundary.Property(element, AutomationElement.IsEnabledProperty, r), true))
                return null;
            return ButtonDefault(element, r, true);
        }

        public NativeObjectState ReadClick(Dictionary<string, object> target, string[] within, Request r)
        {
            return ReadState(target, within, r, true);
        }
        public NativeObjectState ReadExpansion(Dictionary<string, object> target, string[] within, Request r)
        {
            return ReadState(target, within, r, true, true);
        }
        NativeObjectState ReadState(Dictionary<string, object> target, string[] within, Request r, bool click,
                                    bool expansion = false)
        {

            // Resolve the retained object first; provider calls may change the
            // UI, so scope/ancestors/modal are checked once after those calls.
            // Repeated global scans cannot make independent UIA calls atomic.
            var window = store.Validate(target, r);
            if (window == null || target["node"] == null)
                throw new Failure("invalid_request", "object input needs an observed native element");
            var node = store.Node((string)target["node"], (string)target["surface"], r);
            var element = node.Element;
            var state = new NativeObjectState { Native = node };
            Action metadata = () =>
            {
                var role = NativeObjectValueObservation.Property(
                    () => NativeUiaBoundary.Property(element, AutomationElement.ControlTypeProperty, r), r) as ControlType;
                state.Role = role == null ? null : role.ProgrammaticName;
                state.Label = NativeUiaBoundary.Label(element, r);
                state.Enabled = NativeObjectValueObservation.Property(
                    () => NativeUiaBoundary.Property(element, AutomationElement.IsEnabledProperty, r), r) as bool?;
                r.Check();
                var patterns = NativeClickObjectObservation.Patterns(state,
                    () => new HashSet<int>(element.GetSupportedPatterns().Select(p => p.Id)), ActivationPatterns,
                    id => UiaClient.Call(() => element.Native.GetCurrentPattern(id)) != null, r, LegacyPatternId);
                state.Actions = NativeUiaActions.Names(patterns);
                if ((state.Role == null || state.Role == "ControlType.MenuItem") &&
                    NativeMenuBarHit.UsesDesktopKeys(window.Native.Handle, element, r))
                {
                    state.Actions = new string[0];
                    if (!OfferMenu(state, node, r)) state.ActionUnavailable = NativeMenuBarHit.Unavailable;
                }
                else if (state.Role == "ControlType.MenuItem" && (element.Accessible != null ||
                    patterns.Contains(LegacyPatternId) && !patterns.Contains(ExpandCollapsePattern.Pattern.Id)))
                {
                    bool managed = false;
                    try
                    {
                        var menu = NativeAccessibleReference.Menu(element, r, out managed);
                        bool expanded = false;
                        var action = menu == null ? null : menu.ActionName(element, out expanded);
                        if (expanded) state.Expanded = true;
                        if (action != null) state.Actions = new[] { action };
                        else if (managed) state.Actions = new string[0];
                        if (r.MinimumInput && menu != null && !expanded && state.Actions.Length == 0)
                            state.NoMenuSurface = menu.NoMenuSurface(element);
                    }
                    catch (COMException error)
                    {
                        if ((uint)error.HResult == 0x80040201) throw;
                        if (managed) state.Actions = new string[0];
                    }
                    r.Check();
                }
                if (click && state.Role == "ControlType.Button" && patterns.Contains(InvokePattern.Pattern.Id) &&
                    !patterns.Contains(ExpandCollapsePattern.Pattern.Id) && !patterns.Contains(TogglePattern.Pattern.Id) &&
                    !patterns.Contains(SelectionItemPattern.Pattern.Id))
                {
                    state.ExpandMenuContent = NativePointerProperty.Optional(
                        () => NativeMenuBarHit.ContentExpansion(element, state.Label, r), r);
                    if (state.ExpandMenuContent != null)
                    {
                        state.Actions = new[] { "ExpandCollapse.Expand" };
                        state.CollapsedExpansion = true;
                        return;
                    }
                }
                if (click && (state.Role == "ControlType.CheckBox" || state.Role == "ControlType.Button" &&
                    patterns.Contains(InvokePattern.Pattern.Id) && !patterns.Contains(TogglePattern.Pattern.Id)) &&
                    patterns.Contains(LegacyPatternId) &&
                    !patterns.Contains(ExpandCollapsePattern.Pattern.Id) && !patterns.Contains(SelectionItemPattern.Pattern.Id))
                {
                    // This optional query cannot invalidate independently qualified UIA patterns.
                    try
                    {
                        if (ButtonDefault(element, r, state.Role == "ControlType.CheckBox") != null)
                            state.Actions = state.Actions.Concat(new[] { NativeClickAction.LegacyDefault }).ToArray();
                    }
                    catch (COMException error) { if ((uint)error.HResult == 0x80040201) throw; }
                    r.Check();
                }
                if (expansion && patterns.Contains(ExpandCollapsePattern.Pattern.Id))
                {
                    var observed = NativeObjectValueObservation.Property(
                        () => NativeUiaBoundary.Property(element, ExpandCollapsePattern.ExpandCollapseStateProperty, r), r);
                    if (observed is ExpandCollapseState)
                    {
                        state.CollapsedExpansion = (ExpandCollapseState)observed == ExpandCollapseState.Collapsed;
                        state.Expanded = (ExpandCollapseState)observed == ExpandCollapseState.Expanded;
                    }
                }
                state.Replaceable = false;
                if (!click && patterns.Contains(ValuePattern.Pattern.Id))
                {
                    NativeObjectValueObservation.Read(
                        state, () => NativeUiaBoundary.Property(element, ValuePattern.IsReadOnlyProperty, r),
                        () => NativeUiaBoundary.Property(element, AutomationElement.IsPasswordProperty, r),
                        () => NativeUiaBoundary.Property(element, ValuePattern.ValueProperty, r), r);
                }
            };
            if (click)
                NativeClickObjectObservation.Read(state, metadata, () => boundary.Validate(target, within, r), r);
            else
            {
                metadata();
                boundary.Validate(target, within, r);
            }

            return state;
        }

        static Action WithRepaint(Action mutate)
        {
            return () =>
            {
                try
                {
                    mutate();
                }
                finally
                {
                    Native.NoteVisualInput();
                }
            };
        }

        [DllImport("user32.dll", EntryPoint = "PostMessageW", SetLastError = true)]
        static extern bool PostWindowMessage(IntPtr window, uint message, IntPtr key, IntPtr value);

        static Action PrepareClose(NativeWindowRecord window, Request r)
        {
            var w = window.Native;
            // Only discovery is optional. Once either call has entered USER or
            // the application, a missing confirmation never authorizes another.
            if (window.RootNode != null)
            {
                try
                {
                    var root = UiaElement.FromHandle(w.Handle);
                    object provider;
                    if (root != null && root.Native.CurrentNativeWindowHandle == w.Handle &&
                        root.TryGetCurrentPattern(WindowPattern.Pattern, out provider))
                    {
                        var pattern = (UIA.IUIAutomationWindowPattern)provider;
                        return () => { w.Validate(); pattern.Close(); };
                    }
                }
                catch (COMException) { r.Check(); }
            }
            return () => {
                w.Validate();
                if (!PostWindowMessage(w.Handle, 0x10, IntPtr.Zero, IntPtr.Zero))
                    throw new DirectedNotSent("input_unavailable", "WM_CLOSE failed (Win32 " +
                                              Marshal.GetLastWin32Error() + ")");
            };
        }

        public Action CommitDropDownSelection(NativeObjectState state, Request r)
        {
            var node = state.Native as NativeNodeRecord;
            if (node == null || (state.Role != null && state.Role != "ControlType.ListItem"))
                return null;
            var list = IntPtr.Zero;
            var current = node.Element;
            // The item, then its list: a deeper owner window is not this drop-down.
            for (var depth = 0; current != null && depth < 2; depth++)
            {
                r.Check();
                list = current.Native.CurrentNativeWindowHandle;
                if (list != IntPtr.Zero)
                    break;
                current = UiaClient.Parent(current);
            }
            r.Check();
            if (list == IntPtr.Zero || Native.Class(list) != "ComboLBox" || !Native.IsWindowVisible(list))
                return null;
            if (state.Role == null && node.Element.Native.CurrentControlType != ControlType.ListItem.Id)
                return null;
            return WithRepaint(NativeDropDownCommit.Click(list, r));
        }

        public Action Prepare(NativeObjectState state, string unit, string action, string text, Request r)
        {
            if (action == "Window.Close" && state.Native is NativeWindowRecord)
                return PrepareClose((NativeWindowRecord)state.Native, r);
            var node = (NativeNodeRecord)state.Native;
            var element = node.Element;
            object pattern;
            r.Check();
            if (unit == "native_value_replace")
            {
                if (!element.TryGetCurrentPattern(ValuePattern.Pattern, out pattern))
                    throw new Failure("input_unavailable", "the addressed ValuePattern is no longer available");
                var value = (UIA.IUIAutomationValuePattern)pattern;
                if (NativeObjectValueObservation.Property(() => value.CurrentIsReadOnly != 0, r) as bool? == true)
                    throw new Failure("input_unavailable", "the addressed value became read-only");
                r.Check();
                if (element.Accessible != null && element.Accessible.CellEditor(element) != null)
                    throw new Failure("input_unavailable", "the cell entered editing before value replacement");
                r.Check();
                return WithRepaint(() => value.SetValue(text));
            }

            if (state.Role == "ControlType.MenuItem" &&
                (action == NativeClickAction.LegacyDefault || action == NativeClickAction.OpenSubmenu))
            {
                bool managed;
                var menu = NativeAccessibleReference.Menu(element, r, out managed);
                if (menu == null) throw new Failure("input_unavailable", "the original menu peer is no longer available");
                return WithRepaint(menu.Resolve(element, action, r));
            }
            if (action == NativeClickAction.LegacyDefault && (state.Role == "ControlType.CheckBox" || state.Role == "ControlType.Button"))
            {
                var original = ButtonDefault(element, r, state.Role == "ControlType.CheckBox");
                if (original == null) throw new Failure("input_unavailable", "the original button lost its default action");
                return original;
            }
            if (action == "ExpandCollapse.Expand" && state.ExpandMenuContent != null)
                return WithRepaint(state.ExpandMenuContent);
            AutomationPattern type;
            if (!NativeUiaActions.Patterns.TryGetValue(action, out type) ||
                !element.TryGetCurrentPattern(type, out pattern))
                throw new Failure("input_unavailable", "the selected UIA pattern is no longer available");
            r.Check();
            switch (action)
            {
            case "Invoke.Invoke":
                return WithRepaint(() => ((UIA.IUIAutomationInvokePattern)pattern).Invoke());
            case "Toggle.Toggle":
                return WithRepaint(() => ((UIA.IUIAutomationTogglePattern)pattern).Toggle());
            case "SelectionItem.Select":
            case "SelectionItem.AddToSelection":
                return WithRepaint(() => {
                    var selection = (UIA.IUIAutomationSelectionItemPattern)pattern;
                    if (action == "SelectionItem.Select") selection.Select();
                    else selection.AddToSelection();
                    node.Window.LastSelection = node.Id;
                });
            case "SelectionItem.RemoveFromSelection":
                return WithRepaint(() => ((UIA.IUIAutomationSelectionItemPattern)pattern).RemoveFromSelection());
            case "ExpandCollapse.Expand":
                return WithRepaint(() => ((UIA.IUIAutomationExpandCollapsePattern)pattern).Expand());
            case "ExpandCollapse.Collapse":
                return WithRepaint(() => ((UIA.IUIAutomationExpandCollapsePattern)pattern).Collapse());
            case "ScrollItem.ScrollIntoView":
                return WithRepaint(() => ((UIA.IUIAutomationScrollItemPattern)pattern).ScrollIntoView());
            case "Window.Close":
                return WithRepaint(() => ((UIA.IUIAutomationWindowPattern)pattern).Close());
            default:
                throw new Failure("invalid_request", "unknown native UIA action");
            }
        }
    }
}
