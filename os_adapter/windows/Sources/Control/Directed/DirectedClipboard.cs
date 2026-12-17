// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Threading;

namespace ComputerUse.Windows
{
    internal interface INativeClipboardWindow
    {
        Window ClipboardReceiver { get; }
        string ClipboardSession { get; }
    }

    // A new message-only window in the backup process owns the temporary
    // publication, including while the worker clears or restores the data.
    // The pipe never carries clipboard data, format handles or paste text.
    internal sealed partial class NativeClipboardWin32
    {
        readonly Func<Dictionary<string, object>, Request, object> protect;
        string protectionId;
        uint? protectedSequence;
        IntPtr protectedOwner, workerWindow;
        EventWaitHandle restored;
        bool backupRecovery;
        Window consumer;
        bool documentPaste;
        double publishedAt;

        static string CompletionName(string id)
        {
            return @"Local\ComputerUse.Clipboard." + Guid.ParseExact(id, "N").ToString("N");
        }

        object ProtectCommand(string op, uint sequence, Request request)
        {
            var command = Wire.Obj("op", op, "id", protectionId, "owner", actor.Handle.ToInt64().ToString(),
                                   "sequence", (long)sequence);
            if (op == "protectClipboard") command["source"] = DirectedInputClient.Identity(consumer);
            return protect(Wire.Obj("command", command, "timeout", 500), request);
        }

        public void Protect(INativeWindowPasteReceiver receiver, Request request)
        {
            var window = receiver as INativeClipboardWindow;
            if (protect == null || window == null) throw new Failure("input_unavailable", "clipboard backup unavailable");
            consumer = window.ClipboardReceiver;
            string session = window.ClipboardSession;
            documentPaste = session != null;
            protectionId = session ?? Guid.NewGuid().ToString("N");
            var reply = Wire.Object(ProtectCommand("protectClipboard", 0, request));
            Wire.Keys(reply, "window,sequence");
            protectedSequence = (uint)Wire.Num(reply, "sequence", 0, UInt32.MaxValue, true);
            protectedOwner = new IntPtr(Int64.Parse(Wire.Str(reply, "window")));
            try { restored = EventWaitHandle.OpenExisting(CompletionName(protectionId)); }
            catch (WaitHandleCannotBeOpenedException)
            {
                throw new Failure("input_unavailable", "the backup ended before clipboard publication");
            }
        }

        internal object Backup(string id, IntPtr publisher, Window receiver, Request request, bool document)
        {
            documentPaste = document;
            double until = Math.Min(request.Deadline, Wire.Now + 400);
            while (!actor.Invoke(() => {
                if (!OpenClipboard(actor.Handle)) return false;
                opened = true;
                try { return CaptureSnapshot(request); }
                finally { Close(); }
            }))
            {
                if (Wire.Now + 10 >= until)
                    throw new Failure("input_unavailable", "cannot snapshot the clipboard before the directed paste");
                request.Wait(10);
            }
            workerWindow = publisher;
            protectedOwner = actor.Handle;
            consumer = receiver;
            restored = new EventWaitHandle(false, EventResetMode.ManualReset, CompletionName(id));
            return Wire.Obj("sequence", (long)originalSequence, "window", protectedOwner.ToInt64().ToString());
        }

        internal void Confirm(IntPtr publisher, uint sequence)
        {
            if (publisher != workerWindow || sequence == 0 || sequence == originalSequence ||
                changed || GetClipboardOwner() != protectedOwner || GetClipboardSequenceNumber() != sequence)
                throw new Failure("input_unavailable", "the temporary clipboard changed before confirmation");
            publicationSequence = sequence;
            publishedAt = Wire.Now;
            temporary = changed = true;
        }

        internal bool ConfirmedPublication { get { return temporary && changed && OwnsPublication(); } }

        public void AwaitConsumer()
        {
            if (consumer == null || !changed || !OwnsPublication()) return;
            try { consumer.Validate(); }
            catch (Failure) { return; }
            // This signal comes from a separate input queue, outside the
            // clipboard lock. A running receiver usually finishes WM_PASTE
            // before it can respond. It might pump nested messages or hang.
            UIntPtr ignored;
            Native.SendMessageTimeoutRaw(consumer.Handle, 0, IntPtr.Zero, IntPtr.Zero, 1 | 2 | 32, 1000, out ignored);
            // A document frame can acknowledge WM_NULL before its renderer
            // reads the payload. On interrupted observation or worker exit,
            // preserve the existing bounded wait even on an early reply.
            // No wait can prove that a future read will not occur.
            if (documentPaste && saved.Count != 0)
                while (Wire.Now < publishedAt + 1000 && OwnsPublication()) Thread.Sleep(10);
        }

        internal void FinishBackup()
        {
            try
            {
                if (restored.WaitOne(0)) return;
                // The worker can disappear even between EmptyClipboard and
                // SetClipboardData or halfway through returning the formats.
                // Only our per-paste HWND can still own such a partial write.
                if (changed)
                {
                    try { AwaitConsumer(); }
                    catch (Exception) { /* A lost consumer does not invalidate the backup. */ }
                }
                backupRecovery = temporary = changed = true;
                if (Restore() == "failed")
                    throw new Failure("execution_unknown", "clipboard backup recovery failed");
            }
            finally { Dispose(); }
        }
    }
}
