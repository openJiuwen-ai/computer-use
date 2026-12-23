// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Windows.Automation;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeUiaKeyboard
    {
        static bool? SelectionState(NativeNodeRecord node, Request r)
        {
            return NativeObjectValueObservation.Property(
                () => NativeUiaBoundary.Property(node.Element, SelectionItemPattern.IsSelectedProperty, r), r) as bool?;
        }

        DirectedReceiver SelectionReceiver(Dictionary<string, object> binding, string[] within, Window root,
                                           NativeNodeRecord node, IntPtr host)
        {
            if (host == IntPtr.Zero || !Native.Inside(root.Handle, host))
                throw new Failure("input_unavailable", "the selected item has no keyboard host in this window");
            return new DirectedReceiver(this, binding, within, root, host, node, NativeCharacterWin32.ClassIdentity(host),
                                        false, true, IntPtr.Zero, null, null, null, windowOnly: false,
                                        addressed: true, selectionItem: true);
        }

        // UIA selection, the view's focused item and the thread's keyboard
        // receiver can all differ. Request focus only, preserving multiselect.
        // The client disables automatic foreground focus for pattern calls.
        NativeFocusCall SelectionFocus(Window root, NativeNodeRecord node, Request r)
        {
            if (SelectionState(node, r) != true) return null;
            var host = store.NativeHandle(node.Element, r);
            if (host == IntPtr.Zero || !Native.Inside(root.Handle, host)) return null;
            if (Native.Focus(root.Handle) == host && ReportsFocus(node, r)) return new NativeFocusCall();
            const int legacy = (int)UIA.UIA_PatternIds.UIA_LegacyIAccessiblePatternId;
            var pattern = UiaClient.Call(() => node.Element.Native.GetCurrentPattern(legacy))
                as UIA.IUIAutomationLegacyIAccessiblePattern;
            if (pattern == null) return null;
            var recipient = root.BindReceiver(host);
            NativeInputAccess.RequireWindow(host);
            if (SelectionState(node, r) == false || store.NativeHandle(node.Element, r) != host) return null;
            return new NativeFocusCall { Mechanism = "LegacyIAccessible.Select", Send = () => {
                recipient.Validate();
                const int takeFocus = 1; // SELFLAG_TAKEFOCUS
                pattern.Select(takeFocus);
            } };
        }

        // Only the SDK's own most recent selection is a candidate for an App
        // with no local focus. Never search other lists or infer a target by
        // name. An expired selection must leave the App route available.
        void PrepareSelection(Dictionary<string, object> binding, string[] within,
                              Window root, NativeNodeRecord requested, Request r, KeyboardPreparation trace)
        {
            if (Native.GetForegroundWindow() == root.Handle) return;
            var window = boundary.Address(binding, within, r).Window;
            if (requested == null && window.LastSelection == null) return;
            try
            {
                using (UiaClient.TransactionBudget((int)Math.Min(200, r.Deadline - Wire.Now)))
                {
                    var node = requested ?? store.Node(window.LastSelection, root.Scope, r);
                    var call = SelectionFocus(root, node, r);
                    if (call == null || call.Send == null) return;
                    if (requested == null && !DirectedActivation.NeedsFocus(root.Handle, true)) return;
                    trace.Enter(call.Mechanism);
                    call.Send();
                    trace.Acknowledge();
                }
            }
            catch (Exception error)
            {
                r.Check();
                trace.CheckOwnership();
                var failure = error as Failure;
                if (requested == null && (error is ElementNotAvailableException ||
                    failure != null && failure.Code == "stale_target"))
                    window.LastSelection = null;
                else if (!NativePointerProperty.ProbeFailure(error)) throw;
            }
        }
    }
}
