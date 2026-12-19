// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;

namespace ComputerUse.Windows
{
    internal interface INativeClipboardProvider
    {
        INativeClipboardPublication Create();
    }

    internal interface INativeClipboardPublication : IDisposable
    {
        // Changed is set as soon as the old contents are cleared, even if
        // publication later fails. Disposing never rolls back the clipboard.
        bool Changed { get; }
        void Publish(string text, Request request);
        void Validate(Request request);
    }

    // Object paste borrows the clipboard. Computer.paste retains its published
    // text by design and never asks for this transaction.
    internal interface INativeClipboardStandby
    {
        void Protect(INativeWindowPasteReceiver receiver, Request request);
        void AwaitConsumer();
    }

    internal interface INativeClipboardTransaction : INativeClipboardPublication
    {
        void PublishTemporary(string text, Request request);
        bool ReaderAvailable(Request request);
        string Restore();
    }

    internal interface INativeClipboardSequence
    {
        uint Sequence { get; }
    }

    internal static class ClipboardSnapshotIdentity
    {
        internal static bool Matches(uint published, uint current, IntPtr publisher, IntPtr owner, bool alive)
        {
            // A destroyed message-only window may be reported as NULL.
            // A new writer, even one copying identical text, ends our rights.
            return published != 0 && published == current && publisher != IntPtr.Zero &&
                   (owner == publisher || owner == IntPtr.Zero && !alive);
        }
    }

    internal sealed class NativeClipboardCleanupFailure : Exception
    {
        internal NativeClipboardCleanupFailure(string detail) : base(detail)
        {
        }
    }
}
