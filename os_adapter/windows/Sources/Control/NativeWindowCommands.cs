// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Windows.Automation;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeUiaKeyboard : INativeWindowCommands, INativeMenuAccelerator
    {
        // A shortcut advertised by web content is not a frame binding.
        static bool FrameControl(UiaElement element, Window frame, Request r, bool menuBar = false)
        {
            bool menu = element != null && element.Native.CurrentControlType == ControlType.MenuItem.Id;
            bool flyout = false;
            for (int n = 0; element != null && n < 64; n++, element = UiaClient.Parent(element))
            {
                r.Check();
                var role = element.Native.CurrentControlType;
                if (role == ControlType.Document.Id || menuBar && n > 0 &&
                    (role == ControlType.MenuItem.Id || role == ControlType.Menu.Id)) return false;
                if (menu && n == 1 && element.Native.CurrentControlType == ControlType.Menu.Id)
                    flyout = element.Native.CurrentFrameworkId == "XAML";
                var handle = element.Native.CurrentNativeWindowHandle;
                if (handle == IntPtr.Zero) continue;
                if (handle == frame.Handle) return true;
                // An inline XAML menu lives on an owned popup site. Check
                // both the HWND owner and the rest of its live UIA ancestry.
                var popup = Native.GetAncestor(handle, 2);
                // A XAML bar can be hosted on a child site of the frame.
                if (menuBar && popup == frame.Handle) continue;
                if (!flyout || !Native.IsWindowVisible(popup) || Native.GetWindow(popup, 4) != frame.Handle)
                    return false;
            }
            return false;
        }

        static UIA.IUIAutomationElement NavigationField(UiaElement root, Window frame, NativeWindowKey key, Request r)
        {
            var client = UiaClient.Current;
            var location = client.CreatePropertyCondition(AutomationElement.AcceleratorKeyProperty.Id, "Ctrl+L");
            var fields = root.Native.FindAll((UIA.TreeScope)4, location);
            if (fields == null || fields.Length != 1) return null;
            var field = fields.GetElement(0);
            if (field == null || field.CurrentControlType != ControlType.Edit.Id || field.CurrentIsKeyboardFocusable == 0 ||
                field.CurrentHasKeyboardFocus != 0 || field.CurrentIsEnabled == 0 || field.CurrentIsOffscreen != 0 ||
                !FrameControl(UiaClient.Wrap(field), frame, r)) return null;

            var strip = root.Native.FindFirst((UIA.TreeScope)4,
                client.CreatePropertyCondition(AutomationElement.ControlTypeProperty.Id, ControlType.Tab.Id));
            if (strip == null || !FrameControl(UiaClient.Wrap(strip), frame, r)) return null;
            var tabs = strip.FindAll((UIA.TreeScope)4,
                client.CreatePropertyCondition(AutomationElement.ControlTypeProperty.Id, ControlType.TabItem.Id));
            if (tabs == null || tabs.Length < 2) return null;
            if (key.Code >= '1' && key.Code <= '9')
            {
                int index = key.Code == '9' ? tabs.Length - 1 : key.Code - '1';
                var tab = index < tabs.Length ? tabs.GetElement(index) : null;
                if (tab == null || Equals(tab.GetCurrentPropertyValue(SelectionItemPattern.IsSelectedProperty.Id), true))
                    return null;
            }
            return field;
        }

        static bool SetNavigationFocus(Window frame, UIA.IUIAutomationElement field, UIA.IUIAutomationElement target,
                                       KeyboardPreparation trace, bool cleanup)
        {
            if (target == null) return false;
            const int legacy = (int)UIA.UIA_PatternIds.UIA_LegacyIAccessiblePatternId;
            var focus = target.GetCurrentPattern(legacy) as UIA.IUIAutomationLegacyIAccessiblePattern;
            if (focus == null) return false;
            bool fieldFocused = field.CurrentHasKeyboardFocus != 0;
            if (fieldFocused != cleanup) return false;
            frame.Validate();
            if (Native.GetForegroundWindow() == frame.Handle || Native.Focus(frame.Handle) != frame.Handle) return false;
            trace.Enter("LegacyIAccessible.Select", cleanup);
            focus.Select(1); // SELFLAG_TAKEFOCUS only. UIA's automatic foreground focus is disabled.
            trace.Acknowledge();
            return true;
        }

        // A covered document can leave the HWND focused but stop handling
        // accelerators after a tab switch. Its frame can still process the
        // original chord from its location field. Never select a tab here.
        static Action PrepareNavigation(Window frame, NativeWindowKey key, Request r, KeyboardPreparation trace)
        {
            try
            {
                using (UiaClient.TransactionBudget(250))
                {
                    var root = UiaElement.FromHandle(frame.Handle);
                    if (root == null) return null;
                    var field = NavigationField(root, frame, key, r);
                    if (field == null || Wire.Now + 250 >= r.Deadline) return null;
                    var doc = UiaClient.Current.CreatePropertyCondition(AutomationElement.ControlTypeProperty.Id,
                                                                       ControlType.Document.Id);
                    if (root.Native.FindFirst((UIA.TreeScope)4, doc) == null ||
                        !SetNavigationFocus(frame, field, field, trace, false)) return null;
                    return () => ReturnDocumentFocus(frame, root, field, doc, trace);
                }
            }
            catch (Exception error)
            {
                r.Check();
                if (!(error is ElementNotAvailableException || error is COMException ||
                      NativePointerProperty.ProbeFailure(error))) throw;
            }
            return null;
        }

        // A tab can remember the temporary field focus. Return it only
        // if still ours, to the current document, never the old one.
        static void ReturnDocumentFocus(Window frame, UiaElement root, UIA.IUIAutomationElement field,
                                        UIA.IUIAutomationCondition doc, KeyboardPreparation trace)
        {
            try
            {
                using (UiaClient.TransactionBudget(250))
                {
                    if (field.CurrentHasKeyboardFocus == 0) return;
                    var current = root.Native.FindAll((UIA.TreeScope)4, doc);
                    if (current != null && current.Length == 1)
                        SetNavigationFocus(frame, field, current.GetElement(0), trace, true);
                }
            }
            catch (Exception error)
            {
                if (!(error is NativeWindowEnded || error is ElementNotAvailableException ||
                      error is COMException || NativePointerProperty.ProbeFailure(error))) throw;
            }
        }

        // XAML exposes a MenuBar, WPF a Menu. Only examine top-level
        // headers of the frame, never a context menu, document or USER proxy.
        static List<UiaElement> MenuHeaders(Window frame, string accelerator, Request r, double until)
        {
            var root = UiaElement.FromHandle(frame.Handle);
            if (root == null) return null;
            var client = UiaClient.Current;
            int type = AutomationElement.ControlTypeProperty.Id;
            var bars = root.Native.FindAll((UIA.TreeScope)4, client.CreateOrCondition(
                client.CreatePropertyCondition(type, ControlType.MenuBar.Id),
                client.CreatePropertyCondition(type, ControlType.Menu.Id)));
            var headers = new List<UiaElement>();
            foreach (var bar in UiaClient.Elements(bars))
            {
                r.Check();
                if (Wire.Now >= until) return null;
                string framework = bar.Native.CurrentFrameworkId;
                if (!(framework == "XAML" && bar.Native.CurrentControlType == ControlType.MenuBar.Id ||
                      framework == "WPF" && bar.Native.CurrentClassName == "Menu") ||
                    !FrameControl(bar, frame, r, menuBar: true)) continue;
                var children = bar.Native.FindAll((UIA.TreeScope)2,
                    client.CreatePropertyCondition(type, ControlType.MenuItem.Id));
                foreach (var item in UiaClient.Elements(children))
                {
                    r.Check();
                    if (Wire.Now >= until) return null;
                    if (item.Native.CurrentFrameworkId != framework) continue;
                    var state = item.GetCurrentPropertyValue(ExpandCollapsePattern.ExpandCollapseStateProperty);
                    if (Equals(state, ExpandCollapseState.Expanded) ||
                        Equals(state, ExpandCollapseState.PartiallyExpanded)) return null;
                    if (Equals(state, ExpandCollapseState.Collapsed)) headers.Add(item);
                }
            }
            // An already published but disabled or ambiguous binding cannot
            // be made unique by opening an unrelated menu.
            if (headers.Count == 0 || root.Native.FindFirst((UIA.TreeScope)4,
                client.CreatePropertyCondition(AutomationElement.AcceleratorKeyProperty.Id, accelerator)) != null)
                return null;
            return headers;
        }

        static void CloseMenu(Window frame, UIA.IUIAutomationExpandCollapsePattern menu, KeyboardPreparation trace)
        {
            using (UiaClient.TransactionBudget(150))
            {
                frame.Validate();
                if (Native.GetForegroundWindow() != frame.Handle ||
                    (ExpandCollapseState)menu.CurrentExpandCollapseState != ExpandCollapseState.Expanded) return;
                trace.Menu(false);
                menu.Collapse();
                trace.Acknowledge();
            }
        }

        public Action PrepareAccelerator(NativeInputContract contract, string chord, Request r, KeyboardPreparation trace)
        {
            // The foreground queue cannot lend its modifier state. Reserve
            // time for the original keyboard route if no binding is found.
            var accelerator = NativeKeys.Accelerator(chord, realizeMenu: true);
            if (accelerator == null) return null;
            var window = boundary.Validate(contract.Target, contract.Within, r);
            var frame = window.Native;
            double until = Math.Min(r.Deadline - 250, Wire.Now + 750);
            if (Wire.Now >= until || Native.GetForegroundWindow() != frame.Handle) return null;
            using (UiaClient.TransactionBudget(250))
            {
                var headers = NativePointerProperty.Optional(() => MenuHeaders(frame, accelerator, r, until), r);
                if (headers == null) return null;
                foreach (var item in headers)
                {
                    r.Check();
                    trace.CheckOwnership();
                    if (Wire.Now >= until || Native.GetForegroundWindow() != frame.Handle) break;
                    object raw;
                    if (item.Native.CurrentIsEnabled == 0 || item.Native.CurrentIsOffscreen != 0 ||
                        !store.Within(item, window, r) || NativeMenuBarHit.UsesDesktopKeys(frame.Handle, item, r) ||
                        !item.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out raw)) continue;
                    var menu = (UIA.IUIAutomationExpandCollapsePattern)raw;
                    NativeUiaBoundary.SameWindow(window, boundary.Validate(contract.Target, contract.Within, r), r);
                    if (Wire.Now >= until || Native.GetForegroundWindow() != frame.Handle ||
                        (ExpandCollapseState)menu.CurrentExpandCollapseState != ExpandCollapseState.Collapsed) break;
                    trace.Menu(true);
                    trace.CloseFlyout = () => CloseMenu(frame, menu, trace);
                    menu.Expand();
                    trace.Acknowledge();
                    Native.NoteVisualInput();
                    try
                    {
                        var resolve = ResolveCommand(contract.Target, contract.Within, window, accelerator, r, menuOnly: true);
                        if (resolve != null && Native.GetForegroundWindow() == frame.Handle &&
                            (ExpandCollapseState)menu.CurrentExpandCollapseState == ExpandCollapseState.Expanded)
                            return resolve(r);
                    }
                    catch (Failure error)
                    {
                        r.Check();
                        trace.CheckOwnership();
                        if (error.Code != "input_unavailable" || error is InputTakenOver) throw;
                    }
                    trace.ReleaseFlyout();
                }
                return null;
            }
        }

        // Only application-level commands with a published accelerator and a
        // single live Invoke binding. AccessKey and visible labels are not bindings.
        public Func<Request, Action> Command(Dictionary<string, object> target, string[] within, string chord, Request r)
        {
            var accelerator = NativeKeys.Accelerator(chord);
            if (accelerator == null) return null;
            return ResolveCommand(target, within, boundary.Validate(target, within, r), accelerator, r, menuOnly: false);
        }

        Func<Request, Action> ResolveCommand(Dictionary<string, object> target, string[] within, NativeWindowRecord window,
                                             string accelerator, Request r, bool menuOnly)
        {
            try
            {
                var original = FindCommand(window, accelerator, r, menuOnly);
                if (original == null) return null;
                string runtime = NativeReadStore.Runtime(original);
                if (String.IsNullOrEmpty(runtime)) return null;
                return request => {
                    try
                    {
                        var current = FindCommand(window, accelerator, request, menuOnly);
                        object raw;
                        if (current == null || NativeReadStore.Runtime(current) != runtime ||
                            UiaClient.Call(() => UiaClient.Current.CompareElements(original.Native, current.Native)) == 0 ||
                            !current.TryGetCurrentPattern(InvokePattern.Pattern, out raw))
                            throw new Failure("input_unavailable", "the original window's command binding changed");
                        var invoke = (UIA.IUIAutomationInvokePattern)raw;
                        NativeUiaBoundary.SameWindow(window, boundary.Validate(target, within, request), request);
                        request.Check();
                        return () => { invoke.Invoke(); Native.NoteVisualInput(); };
                    }
                    catch (ElementNotAvailableException) { request.Check(); }
                    catch (COMException) { request.Check(); }
                    throw new Failure("input_unavailable", "the accelerator is no longer available");
                };
            }
            catch (ElementNotAvailableException) { r.Check(); return null; }
            catch (COMException) { r.Check(); return null; }
        }

        UiaElement FindCommand(NativeWindowRecord window, string accelerator, Request r, bool menuOnly)
        {
            r.Check();
            var root = UiaElement.FromHandle(window.Native.Handle);
            if (root == null) return null;
            var condition = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                AutomationElement.AcceleratorKeyProperty.Id, accelerator));
            var matches = UiaClient.Call(() => root.Native.FindAll((UIA.TreeScope)4, condition));
            r.Check();
            if (matches == null || matches.Length == 0) return null;
            var element = UiaClient.Wrap(UiaClient.Call(() => matches.GetElement(0)));
            // WPF can expose the same item through the frame and the open
            // popup. Distinct objects with the same accelerator stay ambiguous.
            for (int i = 1; i < matches.Length; ++i)
            {
                r.Check();
                var peer = UiaClient.Wrap(UiaClient.Call(() => matches.GetElement(i)));
                if (element == null || peer == null || NativeReadStore.Runtime(element) != NativeReadStore.Runtime(peer) ||
                    UiaClient.Call(() => UiaClient.Current.CompareElements(element.Native, peer.Native)) == 0) return null;
            }
            if (element == null || !store.Within(element, window, r) || !FrameControl(element, window.Native, r)) return null;
            var role = NativeUiaBoundary.Property(element, AutomationElement.ControlTypeProperty, r);
            if (!Equals(role, ControlType.MenuItem) && (menuOnly || !Equals(role, ControlType.Button))) return null;
            if (Equals(role, ControlType.MenuItem) && NativeMenuBarHit.UsesDesktopKeys(window.Native.Handle, element, r))
                return null;
            if (!Equals(NativeUiaBoundary.Property(element, AutomationElement.IsEnabledProperty, r), true) ||
                !Equals(NativeUiaBoundary.Property(element, AutomationElement.IsInvokePatternAvailableProperty, r), true) ||
                !Equals(NativeUiaBoundary.Property(element, AutomationElement.AcceleratorKeyProperty, r), accelerator))
                return null;
            return element;
        }
    }
}
