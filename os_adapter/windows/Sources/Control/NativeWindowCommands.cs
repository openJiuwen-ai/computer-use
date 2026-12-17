// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Windows.Automation;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeUiaKeyboard : INativeWindowCommands
    {
        // Only application-level commands with a published accelerator and a
        // single live Invoke binding. AccessKey and visible labels are not bindings.
        // Restrict this substitution to editing and application commands.
        // System-wide and clipboard chords have different ownership rules.
        static readonly Dictionary<string, string> CommandKeys = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase) {
            { "ctrl+f", "Ctrl+F" }, { "ctrl+s", "Ctrl+S" },
            { "ctrl+a", "Ctrl+A" }, { "ctrl+z", "Ctrl+Z" }, { "ctrl+y", "Ctrl+Y" },
            { "ctrl+left", "Ctrl+Left" }, { "ctrl+right", "Ctrl+Right" },
            { "ctrl+up", "Ctrl+Up" }, { "ctrl+down", "Ctrl+Down" },
            { "shift+left", "Shift+Left" }, { "shift+right", "Shift+Right" },
            { "shift+up", "Shift+Up" }, { "shift+down", "Shift+Down" }
        };

        public Func<Request, Action> Command(Dictionary<string, object> target, string[] within, string chord, Request r)
        {
            string accelerator;
            if (!CommandKeys.TryGetValue(chord, out accelerator)) return null;
            var window = boundary.Validate(target, within, r);
            try
            {
                var original = FindCommand(window, accelerator, r);
                if (original == null) return null;
                string runtime = NativeReadStore.Runtime(original);
                if (String.IsNullOrEmpty(runtime)) return null;
                return request => {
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
            if (element == null || !store.Within(element, window, r)) return null;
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
