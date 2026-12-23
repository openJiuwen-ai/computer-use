// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using UIA = NativeUIA;
using System.Collections.Generic;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeUiaKeyboard : INativeKeyboardProvider,
                                                      INativeAddressedFocus,
                                                      INativeKeyboardTextProvider,
                                                      INativeAppInsertProvider
    {
        readonly NativeReadStore store;
        readonly Func<Dictionary<string, object>, Request, object> pair;
        readonly NativeUiaBoundary boundary;
        readonly INativeCharacterMessagePort characterMessages;
        sealed class Target
        {
            internal NativeWindowRecord Window;
            internal NativeNodeRecord Node, Editor;
            internal bool InheritedWindow;
            internal Dictionary<string, object> Binding;
            internal string[] Within;
        }
        internal NativeUiaKeyboard(NativeReadStore store,
                                   INativeCharacterMessagePort characterMessages = null,
                                   Func<Dictionary<string, object>, Request, object> pair = null)
        {
            this.pair = pair;
            this.store = store;
            this.characterMessages = characterMessages ?? NativeCharacterWin32.Messages;
            boundary = new NativeUiaBoundary(store);
        }

        void ValidateTarget(Target target, Request r)
        {
            NativeUiaBoundary.SameWindow(target.Window, boundary.Validate(target.Binding, target.Within, r), r);
        }
        // QUERY only: preserve the caller's explicit scope on its original node.
        // Empty scope never queries UIA; earlier target/modal checks remain mandatory.
        void RequireExplicitWithin(Target original, Request request)
        {
            request.Check();
            if (original.Within.Length == 0)
                return;
            if (original.Node == null)
                throw new Failure("invalid_request", "explicit ancestor scope requires the original element");
            boundary.RequireWithin(original.Node, original.Within, original.Node.Window, request);
            request.Check();
        }
        // Only the query specification survives calls. Every result is sampled afresh;
        // no retained-provider query may follow the focused-element cache sample.
        static string SampleFocusedRuntime(ref UIA.IUIAutomationCacheRequest specification, Request request)
        {
            request.Check();
            if (specification == null)
                specification = UiaClient.Cache(new[] { AutomationElement.RuntimeIdProperty.Id });
            var query = specification;
            var current = UiaClient.Call(() => UiaClient.Current.GetFocusedElementBuildCache(query));
            request.Check();
            var ids = current == null ? null
                                      : UiaClient.Call(() => current.GetCachedPropertyValueEx(
                                                           AutomationElement.RuntimeIdProperty.Id, 1)) as int[];
            request.Check();
            return ids == null || ids.Length == 0 ? null : String.Join(".", ids);
        }
        // QUERY: dynamic contract fields only. The original pinned object's
        // identity, ancestry, within/modal boundary and actual focused receiver
        // are checked by the following dispatch stages, not by cached metadata.
        NativeKeyboardState ReadTextDispatchState(Target target, NativeInputContract contract, Request r)
        {
            r.Check();
            var state = new NativeKeyboardState { Native = target, Enabled = true };
            if (target.Node != null)
            {
                var element = target.Node.Element;
                var properties = NativeOriginalTextProperties.Read(element, r);
                state.Role = properties.Role == null ? null : properties.Role.ProgrammaticName;
                state.Enabled = properties.Enabled;
                // Ordinary insertion does not consume selection capability.
                // Replacement still samples it every time, as the old Guard.
                ReadTextCapability(element, state, r, contract.Replacement);
            }
            r.Check();
            return state;
        }

        public NativeKeyboardState Read(Dictionary<string, object> target, string[] within, Request r,
                                        bool text = false)
        {
            var identity = store.ValidateInputTarget(target, r);
            var window = identity.Window;
            if (window == null)
                throw new Failure("invalid_request", "keyboard input needs an observed working window");
            // Borrow this just-validated original record before any provider callback.
            var node = identity.Node;
            var state =
                new NativeKeyboardState { Native = new Target { Window = window, Node = node,
                                                                Binding = new Dictionary<string, object>(target),
                                                                Within = (string[])within.Clone() },
                                          Enabled = true, Focused = node == null, Label = window.Native.Name };
            if (node != null)
            {
                var role =
                    NativeUiaBoundary.Property(node.Element, AutomationElement.ControlTypeProperty, r) as ControlType;
                state.Role = role == null ? null : role.ProgrammaticName;
                state.Label = NativeUiaBoundary.Label(node.Element, r);
                state.Enabled =
                    NativeUiaBoundary.Property(node.Element, AutomationElement.IsEnabledProperty, r) as bool ? ;
                state.Focusable =
                    NativeUiaBoundary.Property(node.Element, AutomationElement.IsKeyboardFocusableProperty, r) as bool
                    ? ;
                if (text || state.Role == "ControlType.ComboBox")
                    ReadTextCapability(node.Element, state, r);
            }

            window = boundary.Validate(target, within, r);
            ((Target)state.Native).Window = window;
            state.InteractionWindow = window;
            var receiver = node;
            // Only editor discovery needs an early focus observation. It cannot authorize
            // input after the provider has been called to verify the original object.
            if (node != null && state.Role == "ControlType.ComboBox" && state.TextWritable == true && !state.TextSelection)
            {
                state.SelectionPreparable = true;
                UiaElement focused = null;
                try
                {
                    r.Check();
                    focused = UiaElement.FocusedElement;
                }
                catch (Exception error)
                {
                    NativeObservationOwnership.PropagateBoundary(error, r);
                }
                r.Check();
                var editor = ResolveEditor(node, focused, r);
                if (editor != null)
                {
                    ((Target)state.Native).Editor = receiver = editor;
                    state.EditorNode = editor.Id;
                    state.EditorOwner = node.Id;
                    var role = NativeUiaBoundary.Property(editor.Element, AutomationElement.ControlTypeProperty, r)
                                   as ControlType;
                    state.EditorRole = role == null ? null : role.ProgrammaticName;
                    ReadTextCapability(editor.Element, state, r);
                    if (state.Enabled == true)
                        state.Enabled = NativeUiaBoundary.Property(editor.Element, AutomationElement.IsEnabledProperty, r)
                                            as bool?;
                    state.Focusable = NativeUiaBoundary.Property(editor.Element,
                        AutomationElement.IsKeyboardFocusableProperty, r) as bool?;
                }
            }

            var handle = window.Native.Handle;
            var inputOwner = receiver == null ? handle :
                store.NativeHandle(receiver.Element, r, out ((Target)state.Native).InheritedWindow);
            // UIA callbacks may run arbitrary application code. Recheck retained
            // identity after them, then sample the native queue immediately last.
            ValidateTarget((Target)state.Native, r);
            if (receiver != null && receiver != node)
                ValidateEditor((Target)state.Native, r);
            var original = (Target)state.Native;
            RequireExplicitWithin(original, r);
            if (receiver != null && !(state.SelectionPreparable && receiver == node))
            {
                UIA.IUIAutomationCacheRequest specification = null;
                try
                {
                    state.Focused = SampleFocusedRuntime(ref specification, r) == receiver.Runtime;
                }
                catch (Exception error)
                {
                    NativeObservationOwnership.PropagateBoundary(error, r);
                    state.Focused = false;
                }
                state.FocusedNode = state.Focused ? receiver.Id : null;
                original.Window.Native.Validate();
            }
            state.Foreground = Native.GetForegroundWindow() == handle;
            var nativeFocus = Native.Focus(handle);
            state.WindowRoute = state.Foreground && NativeKeyboardRoute.Contains(handle, inputOwner, nativeFocus,
                                                                                 node != null && state.Focused);
            if (!text && !state.Foreground && receiver != null && inputOwner != IntPtr.Zero)
            {
                var local = NativeWindowKeyboardFocus.Resolve(handle);
                if (inputOwner == local)
                {
                    var peer = UiaElement.FromHandle(inputOwner);
                    state.LocalFocus = peer != null && NativeReadStore.Runtime(peer) == receiver.Runtime;
                }
                // The same local evidence that permits directed text also
                // satisfies focus(). Do not call a provider's SetFocus to
                // discover whether a shared host retained this editor.
                // UIA's desktop focus is the user's foreground window. A
                // document can retain a windowless focused editor locally.
                if (!state.LocalFocus && receiver.Element.Native.CurrentHasKeyboardFocus != 0 &&
                    NativeReadStore.Runtime(receiver.Element) == receiver.Runtime &&
                    (local == IntPtr.Zero || local == handle || local == inputOwner))
                    state.LocalFocus = true;
                if (!state.LocalFocus && (local == IntPtr.Zero || local == inputOwner))
                    state.LocalFocus = NativeWindowLocalEditor.Find(store, inputOwner, receiver, r) != null;
            }
            if (state.WindowRoute || state.LocalFocus)
                NativeInputAccess.RequireWindow(handle);
            r.Check();
            return state;
        }

        public void RequireIdle(NativeKeyEvent[] events, Request r)
        {
            if (events.Length != 0)
                throw new Failure("invalid_request", "UIA preparation cannot request a desktop key sequence");
            r.Check();
            NativeDesktopState.RequireInput();
            r.Check();
        }

        public NativeFocusCall ResolveFocus(Dictionary<string, object> target, string[] within, Request r)
        {
            var identity = boundary.Address(target, within, r);
            var root = identity.Window.Native;
            var node = identity.Node;
            if (node == null) throw new Failure("invalid_request", "focus requires a specific control");
            var host = store.NativeHandle(node.Element, r);
            bool dedicated = Native.Inside(root.Handle, host) && OwnWindow(node, host, r);
            if (dedicated)
            {
                var recipient = root.BindReceiver(host);
                NativeInputAccess.RequireWindow(host);
                recipient.Validate();
                if (NativeWindowKeyboardFocus.Sample(root.Handle) == host)
                    return new NativeFocusCall();
                // A child can handle a local focus notification without
                // activating the real desktop. This does not prove queue focus.
                if (Native.GetForegroundWindow() != root.Handle)
                    return new NativeFocusCall { Mechanism = "WM_SETFOCUS", Send = () => {
                        UIntPtr ignored;
                        if (Native.SendMessageTimeoutRaw(host, 7, IntPtr.Zero, IntPtr.Zero, 1 | 2 | 32,
                            (uint)Math.Max(1, Math.Min(250, r.Deadline - Wire.Now)), out ignored) == IntPtr.Zero)
                            throw new Failure("execution_unknown", "no acknowledgement for the local focus notification");
                    } };
            }
            // UIA providers can activate their host. Only invoke that method
            // on the caller's original, already-foreground interaction window.
            if (Native.GetForegroundWindow() != root.Handle)
            {
                var selection = SelectionFocus(root, node, r);
                if (selection != null) return selection;
                throw new Failure("input_unavailable", "the covered control has no local focus address");
            }
            var role = NativeObjectValueObservation.Property(
                () => NativeUiaBoundary.Property(node.Element, AutomationElement.ControlTypeProperty, r), r);
            if (Equals(role, ControlType.MenuItem) && NativeMenuBarHit.UsesDesktopKeys(root.Handle, node.Element, r))
                throw new Failure("input_unavailable", "system menu focus needs desktop input");
            NativeUiaBoundary.SameWindow(identity.Window, boundary.Validate(target, within, r), r);
            if (Native.GetForegroundWindow() != root.Handle)
                throw new Failure("input_unavailable", "the original receiver lost desktop focus");
            return new NativeFocusCall { Mechanism = "UIA.SetFocus", Send = () => node.Element.SetFocus() };
        }

        public void Focus(NativeKeyboardState state, Request r)
        {
            var target = (Target)state.Native;
            ValidateTarget(target, r);
            if (target.Node == null)
                throw new Failure("invalid_request", "UIA focus requires a selected element");
            var node =
                target.Editor == null ? store.Node(target.Node.Id, target.Node.Surface, r) : ValidateEditor(target, r);
            if (NativeUiaBoundary.Property(node.Element, AutomationElement.IsKeyboardFocusableProperty, r) as bool? != true)
                throw new Failure("input_unavailable", "the original control no longer supports keyboard focus");
            RequireIdle(new NativeKeyEvent[0], r);
            Native.Released();
            ValidateTarget(target, r);
            if (state.Role == "ControlType.MenuItem" && NativeMenuBarHit.UsesDesktopKeys(target.Window.Native.Handle, node.Element, r))
                throw new Failure("input_unavailable", "the system menu proxy may use desktop keys to request focus");
            // SetFocus providers can activate a window. Never call it to probe
            // an inactive window before foreground preparation is selected.
            if (Native.GetForegroundWindow() != target.Window.Native.Handle)
                throw new Failure("input_unavailable",
                                  "the selected window is no longer foreground; no focus request sent");
            r.Check();
            try
            {
                node.Element.SetFocus();
            }
            finally
            {
                Native.NoteVisualInput();
            }
        }
    }
}
