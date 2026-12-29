// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

namespace ComputerUse.Windows
{
    // A plain Edit or a single paragraph in a native RichEdit has a synchronous, undoable selection edit.
    // Keep typed input off the clipboard and never find another recipient.
    internal sealed class NativeFocusedEdit : INativeSelectionInsertSequence
    {
        readonly IntPtr handle;
        readonly Action<Request> validate;
        string before, insertion, expected;
        const int MaxUnits = 32768;
        const uint GetText = 0x000D, AbortIfHungOrExited = 2 | 32;

        internal NativeFocusedEdit(IntPtr handle, Action<Request> validate)
        {
            this.handle = handle;
            this.validate = validate;
        }

        [DllImport("user32.dll", EntryPoint = "SendMessageTimeoutW", ExactSpelling = true, CharSet = CharSet.Unicode)]
        static extern IntPtr Read(IntPtr hwnd, uint message, IntPtr count, StringBuilder text, uint flags,
                                  uint timeout, out UIntPtr result);

        bool Eligible()
        {
            var identity = NativeCharacterWin32.ClassIdentity(handle);
            if (!identity.Unicode || !(identity.SystemEdit || identity.RichEdit20) ||
                !Native.IsWindowEnabled(handle) || !Native.IsWindowVisible(handle)) return false;
            var style = NativeSelectionInsertWin32.ObserveStyle(handle);
            if (!style.HasValue) return false;
            if (identity.SystemEdit)
                return NativeSelectionInsertMechanism.Resolve(identity, style.Value, false) != null;
            // No wrappers, password, read-only, numeric, or case-converting fields.
            const long restricted = 8 | 16 | 32 | 0x800 | 0x2000;
            return (style.Value & restricted) == 0 &&
                   String.Equals(identity.NativeClass, identity.RealClass, StringComparison.OrdinalIgnoreCase);
        }

        string Value(Request r)
        {
            validate(r);
            if (!Eligible()) return null;
            int length = NativeSelectionInsertWin32.TextLength(handle, r);
            if (length > MaxUnits) return null;
            var buffer = new StringBuilder(length + 2);
            UIntPtr copied;
            uint timeout = (uint)Math.Max(1, Math.Min(100, r.Deadline - Wire.Now));
            if (Read(handle, GetText, new IntPtr(buffer.Capacity), buffer, AbortIfHungOrExited, timeout, out copied) == IntPtr.Zero ||
                copied.ToUInt64() != (ulong)length || buffer.Length != length) return null;
            return buffer.ToString();
        }

        internal bool TryInsert(string text, NativeWriteOperation operation, Request r, Dictionary<string, object> result)
        {
            if (text.Length > MaxUnits || !Eligible()) return false;
            NativeSelectionInsertState initial;
            try
            {
                initial = Read(r);
                before = Value(r);
                var range = initial.Selection;
                // RichEdit selection offsets may count paragraph breaks differently from WM_GETTEXT.
                if (before == null || before.IndexOfAny(new[] { '\r', '\n' }) >= 0 || range.End > before.Length ||
                    before.Length - (range.End - range.Start) + text.Length > MaxUnits) return false;
                insertion = text;
            }
            catch (Failure error)
            {
                r.Check();
                if (error.Code != "input_unavailable") throw;
                return false;
            }
            NativeSelectionInsertPipeline.Run(new NativeSelectionInsertOffer(this, initial), text, operation, r, result);
            // A successful message can still truncate at the control's text limit.
            // Never include the prior field contents in diagnostics or retry the input.
            string actual;
            try { actual = Value(r); }
            catch (Failure error)
            {
                if (error.Code != "input_unavailable") throw;
                actual = null;
            }
            if (actual == null)
                throw new Failure("execution_unknown", "The edit was dispatched but its value could not be verified. No replay.");
            if (actual != expected)
                throw new Failure("execution_unknown", "The field differs after editing (expected " + expected.Length +
                    " UTF-16 units, observed " + actual.Length + "). Check the current value. No replay.");
            result["confirmation"] = "confirmed";
            result["detail"] = "Verified the full edited value in the original focused control. Submission is separate.";
            return true;
        }

        public NativeSelectionInsertState Read(Request r)
        {
            validate(r);
            return new NativeSelectionInsertState {
                Role = "Edit", Enabled = true, Writable = true, Eligible = Eligible(), Ready = true,
                Selection = NativeSelectionInsertWin32.Selection(handle, r)
            };
        }

        public void ValidateFinal(NativeSelectionInsertState state, Request r)
        {
            var range = state.Selection;
            if (Value(r) != before || range.End > before.Length)
                throw new Failure("input_unavailable", "The original field changed before input.");
            expected = before.Remove(range.Start, range.End - range.Start).Insert(range.Start, insertion);
            validate(r);
            if (!Eligible()) throw new Failure("input_unavailable", "The original edit changed before input.");
        }
        public IDisposable CreateBuffer(string text) { return NativeSelectionInsertWin32.CreateBuffer(text); }
        public NativeSelectionInsertSendResult Send(IDisposable buffer, int timeoutMs)
        {
            return NativeSelectionInsertWin32.Send(handle, buffer, timeoutMs);
        }
    }
}
