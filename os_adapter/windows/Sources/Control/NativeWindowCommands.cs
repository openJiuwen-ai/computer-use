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
        static bool FrameControl(UiaElement element, Window frame, Request r)
        {
            bool menu = element != null && element.Native.CurrentControlType == ControlType.MenuItem.Id;
            bool flyout = false;
            for (int n = 0; element != null && n < 64; n++, element = UiaClient.Parent(element))
            {
                r.Check();
                if (element.Native.CurrentControlType == ControlType.Document.Id) return false;
                if (menu && n == 1 && element.Native.CurrentControlType == ControlType.Menu.Id)
                    flyout = element.Native.CurrentFrameworkId == "XAML";
                var handle = element.Native.CurrentNativeWindowHandle;
                if (handle == IntPtr.Zero) continue;
                if (handle == frame.Handle) return true;
                // An inline XAML menu lives on an owned popup site. Check
                // both the HWND owner and the rest of its live UIA ancestry.
                var popup = Native.GetAncestor(handle, 2);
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

        // Some XAML menu bars materialize the bindings only while expanded.
        // The header ID only limits where to look. Never infer a command from
        // its name, position, access key or an application-specific command ID.
        UIA.IUIAutomationExpandCollapsePattern FileFlyout(NativeWindowRecord window, Request r)
        {
            var root = UiaElement.FromHandle(window.Native.Handle);
            if (root == null) return null;
            var match = UiaClient.Current.CreatePropertyCondition(AutomationElement.AutomationIdProperty.Id, "File");
            var items = root.Native.FindAll((UIA.TreeScope)4, match);
            if (items == null || items.Length != 1) return null;
            var item = UiaClient.Wrap(items.GetElement(0));
            if (item == null || item.Native.CurrentControlType != ControlType.MenuItem.Id ||
                item.Native.CurrentFrameworkId != "XAML" || item.Native.CurrentIsEnabled == 0 ||
                item.Native.CurrentIsOffscreen != 0 || !store.Within(item, window, r) ||
                NativeMenuBarHit.UsesDesktopKeys(window.Native.Handle, item, r)) return null;
            var bar = UiaClient.Parent(item);
            if (bar == null || bar.Native.CurrentControlType != ControlType.MenuBar.Id) return null;
            var expanded = UiaClient.Current.CreatePropertyCondition(ExpandCollapsePattern.ExpandCollapseStateProperty.Id,
                                                                     (int)ExpandCollapseState.Expanded);
            if (bar.Native.FindFirst((UIA.TreeScope)2, expanded) != null) return null;
            object raw;
            if (!item.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out raw)) return null;
            var menu = (UIA.IUIAutomationExpandCollapsePattern)raw;
            return (ExpandCollapseState)menu.CurrentExpandCollapseState == ExpandCollapseState.Collapsed ? menu : null;
        }

        public Action PrepareAccelerator(NativeInputContract contract, string chord, Request r, KeyboardPreparation trace)
        {
            // The foreground queue cannot lend its modifier state. Do not
            // activate a covered window or search menus for arbitrary keys.
            if (NativeKeys.Accelerator(chord) != "Ctrl+S" || Wire.Now + 250 >= r.Deadline) return null;
            var window = boundary.Validate(contract.Target, contract.Within, r);
            var frame = window.Native;
            if (Native.GetForegroundWindow() != frame.Handle) return null;
            using (UiaClient.TransactionBudget(250))
            {
                var menu = NativePointerProperty.Optional(() => FileFlyout(window, r), r);
                if (menu == null || Wire.Now + 250 >= r.Deadline) return null;
                NativeUiaBoundary.SameWindow(window, boundary.Validate(contract.Target, contract.Within, r), r);
                if (Native.GetForegroundWindow() != frame.Handle) return null;
                trace.Menu(true);
                trace.CloseFlyout = () => {
                    using (UiaClient.TransactionBudget(150))
                    {
                        frame.Validate();
                        if (Native.GetForegroundWindow() != frame.Handle ||
                            (ExpandCollapseState)menu.CurrentExpandCollapseState != ExpandCollapseState.Expanded) return;
                        trace.Menu(false);
                        menu.Collapse();
                        trace.Acknowledge();
                    }
                };
                menu.Expand();
                trace.Acknowledge();
                Native.NoteVisualInput();
                // Reuse the normal unique, live, window-scoped accelerator
                // lookup. Only a missing binding can fall back to the key.
                try
                {
                    var resolve = Command(contract.Target, contract.Within, chord, r);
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
                return null;
            }
        }

        // Only application-level commands with a published accelerator and a
        // single live Invoke binding. AccessKey and visible labels are not bindings.
        public Func<Request, Action> Command(Dictionary<string, object> target, string[] within, string chord, Request r)
        {
            var accelerator = NativeKeys.Accelerator(chord);
            if (accelerator == null) return null;
            var window = boundary.Validate(target, within, r);
            try
            {
                var original = FindCommand(window, accelerator, r);
                if (original == null) return null;
                string runtime = NativeReadStore.Runtime(original);
                if (String.IsNullOrEmpty(runtime)) return null;
                return request => {
                    try
                    {
                        var current = FindCommand(window, accelerator, request);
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

        UiaElement FindCommand(NativeWindowRecord window, string accelerator, Request r)
        {
            r.Check();
            var root = UiaElement.FromHandle(window.Native.Handle);
            if (root == null) return null;
            var condition = UiaClient.Call(() => UiaClient.Current.CreatePropertyCondition(
                AutomationElement.AcceleratorKeyProperty.Id, accelerator));
            var matches = UiaClient.Call(() => root.Native.FindAll((UIA.TreeScope)4, condition));
            r.Check();
            if (matches == null || matches.Length != 1) return null;
            var element = UiaClient.Wrap(UiaClient.Call(() => matches.GetElement(0)));
            if (element == null || !store.Within(element, window, r) || !FrameControl(element, window.Native, r)) return null;
            var role = NativeUiaBoundary.Property(element, AutomationElement.ControlTypeProperty, r);
            if (!Equals(role, ControlType.Button) && !Equals(role, ControlType.MenuItem)) return null;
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
