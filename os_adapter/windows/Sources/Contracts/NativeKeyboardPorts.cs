// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    internal struct NativeKeyEvent
    {
        internal ushort Code;
        internal bool Up, Extended, Unicode;
        internal NativeKeyEvent(ushort code, bool up, bool unicode = false)
        {
            Code = code;
            Up = up;
            Unicode = unicode;
            Extended = !unicode && (code >= 33 && code <= 46 || code == 91 || code == 93);
        }
    }

    internal sealed class NativeKeyboardState
    {
        internal object Native;
        internal NativeWindowRecord InteractionWindow;
        internal string Role, Label, EditorRole, FocusedNode, EditorNode, EditorOwner;
        internal bool? Enabled, Focusable, TextWritable;
        internal bool TextSelection, SelectionPreparable, WritableTextRange;
        internal bool Foreground, WindowRoute, Focused, LocalFocus;
        internal bool Ready
        {
            get {
                return Enabled == true && (LocalFocus || Foreground && WindowRoute && Focused);
            }
        }
    }

    internal sealed class NativeFocusCall
    {
        internal string Mechanism;
        internal Action Send; // null only when already focused
    }

    internal interface INativeAddressedFocus
    {
        // Resolve and recheck inside the selected native execution step.
        NativeFocusCall ResolveFocus(Dictionary<string, object> target, string[] within, Request request);
    }

    internal interface INativeKeyboardProvider
    {
        NativeKeyboardState Read(Dictionary<string, object> target, string[] within, Request request,
                                 bool text = false);
        void RequireIdle(NativeKeyEvent[] events, Request request);
        void Focus(NativeKeyboardState state, Request request);
    }

    // One fresh sample for one typed scalar/selection guard, inside the same
    // native execute call. No result grants authority to a later scalar.
    // Composite discovery and clipboard sequences retain their original path.
    internal interface INativeTypedTextDispatchSequence : INativeKeyboardSequence
    {
        bool SupportsDispatchSampling { get; }
        void CheckNativeRecipient(Request request);
        NativeKeyboardState ReadDispatchState(NativeInputContract contract, Request request);
        void ValidateDispatchScope(Request request);
        void ValidateDispatchReceiver(Request request);
        void ValidateDispatchExplicitScope(Request request);
        void ValidateDispatchFocus(Request request);
        void ValidateDispatchQueue(NativeKeyboardState state, Request request);
    }
}
