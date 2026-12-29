// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    // Explicit authorized desktop input follows the real foreground queue. It
    // does not infer an Element, activate a window, or query an application's
    // UIA provider. Addressed App/Element operations retain their own contracts.
    internal sealed class NativeDesktopKeyboard : INativeKeyboardProvider, INativeGlobalKeyboardAuthority,
                                                  INativeKeyboardTextProvider
    {
        readonly bool globalInputAllowed;
        sealed class Receiver
        {
            internal IntPtr Window, Focus;
            internal uint Pid;
            internal long Generation;
        }

        internal NativeDesktopKeyboard(bool allowGlobalInput = false)
        {
            globalInputAllowed = allowGlobalInput;
        }

        static void Check(Request r)
        {
            r.Check();
            if (!Native.Interactive())
                throw Failure.DesktopUnavailable("desktop input requires the unlocked interactive desktop");
            NativeDesktopState.RequireInput();
        }

        public NativeKeyboardState Read(Dictionary<string, object> target, string[] within, Request r,
                                        bool text = false)
        {
            NativeGlobalInput.Require(globalInputAllowed);
            Check(r);
            if (!NativeBinding.IsGlobal(target) || within.Length != 0)
                throw new Failure("invalid_request", "desktop keyboard cannot address a window or element");
            var window = Native.GetForegroundWindow();
            NativeInputAccess.RequireWindow(window, "foreground window");
            var focus = text && window != IntPtr.Zero ? Native.Focus(window) : IntPtr.Zero;
            var receiver =
                new Receiver { Window = window, Focus = focus, Pid = focus == IntPtr.Zero ? 0 : Native.PID(focus),
                               Generation = focus == IntPtr.Zero ? 0 : Native.Generation(focus) };
            // A global shortcut can operate the shell even with no focused edit.
            // Text needs an actual native recipient, which the sequence pins.
            // Desktop input follows the system queue. A missing GUI thread
            // sample is common in terminal windows and is not a failed send.
            bool ready = !text || focus == IntPtr.Zero || Native.Inside(window, focus);
            Check(r);
            return new NativeKeyboardState { Native = receiver,  Label = "Foreground desktop", Enabled = true,
                                             Foreground = true,  WindowRoute = ready,          Focused = ready,
                                             TextWritable = true };
        }

        public void RequireIdle(NativeKeyEvent[] events, Request r)
        {
            NativeGlobalInput.Require(globalInputAllowed);
            Check(r);
        }

        public bool Held(int code) { return Native.GetAsyncKeyState(code) < 0; }

        public void Focus(NativeKeyboardState state, Request r)
        {
            throw new Failure("invalid_request", "desktop input has no addressed element to focus");
        }

        public void RequireGlobalInput()
        {
            NativeGlobalInput.Require(globalInputAllowed);
        }

        public int Send(NativeKeyEvent[] events)
        {
            var inputs = events.Select(e => Native.Key(e.Code, e.Up, e.Unicode, e.Extended)).ToArray();
            return (int)Native.SendInput((uint)inputs.Length, inputs, Marshal.SizeOf(typeof(Native.INPUT)), globalInputAllowed);
        }

        sealed class Sequence : INativeKeyboardSequence, INativeFocusedInsert
        {
            readonly Receiver original;
            internal Sequence(Receiver receiver, Request r)
            {
                original = receiver;
                Validate(r);
            }

            public bool TryInsert(string text, NativeWriteOperation operation, Request request,
                                  Dictionary<string, object> result)
            {
                if (original.Focus == IntPtr.Zero) return false;
                return new NativeFocusedEdit(original.Focus, ValidateEdit).TryInsert(text, operation, request, result);
            }

            void ValidateEdit(Request request)
            {
                Validate(request);
                if (original.Window != Native.GetForegroundWindow() || original.Focus != Native.Focus(original.Window))
                    throw new Failure("input_unavailable", "The initial desktop edit no longer has focus.");
            }

            public void Validate(Request r)
            {
                Check(r);
                NativeInputAccess.RequireWindow(original.Window, "foreground window");
                var now = Native.GetForegroundWindow();
                var focus = now == IntPtr.Zero ? IntPtr.Zero : Native.Focus(now);
                if (original.Window != IntPtr.Zero && now != IntPtr.Zero && now != original.Window ||
                    original.Focus != IntPtr.Zero &&
                    (!Native.IsWindow(original.Focus) || focus != IntPtr.Zero && focus != original.Focus ||
                     Native.PID(original.Focus) != original.Pid || Native.Generation(original.Focus) != original.Generation))
                    throw new Failure("input_unavailable",
                                      "the native desktop text recipient changed; remaining text was not sent");
            }
        }

        public INativeKeyboardSequence BeginSequence(NativeKeyboardState state, Request r)
        {
            return new Sequence((Receiver)state.Native, r);
        }
        public NativeTextSelection Selection(NativeKeyboardState state, Request r)
        {
            throw new Failure("invalid_request", "desktop typing inserts text; replacement requires an Element");
        }

        public void SelectAll(NativeKeyboardState state, Request r)
        {
            throw new Failure("invalid_request", "desktop typing does not implicitly select all");
        }
    }
}
