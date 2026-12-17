// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Threading;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeClipboardWin32
    {
        sealed class SavedFormat
        {
            internal uint Format;
            internal IntPtr Data;
        }

        readonly List<SavedFormat> saved = new List<SavedFormat>();
        bool temporary, requireEmpty;
        IntPtr originalOwner;
        uint originalSequence, publicationSequence;

        public void PublishTemporary(string text, Request request)
        {
            temporary = true;
            Publish(text, request);
            if (protectedSequence.HasValue)
            {
                Validate(request);
                ProtectCommand("confirmClipboard", publicationSequence, request);
            }
        }

        bool OriginalUnchanged()
        {
            return GetClipboardOwner() == originalOwner && GetClipboardSequenceNumber() == originalSequence;
        }

        bool OwnsPublication()
        {
            if (protectedOwner != IntPtr.Zero)
            {
                var current = GetClipboardOwner();
                return ClipboardSnapshotIdentity.Matches(publicationSequence, GetClipboardSequenceNumber(),
                    protectedOwner, current, Native.IsWindow(protectedOwner));
            }
            return GetClipboardOwner() == actor.Handle &&
                   (!temporary || publicationSequence != 0 && GetClipboardSequenceNumber() == publicationSequence);
        }

        // Runs with the clipboard locked on the owner thread. Materialize delayed
        // formats before clearing anything. A renderer can change the sequence, in
        // which case the next bounded attempt starts with a fresh format list.
        internal static void RequireEmptyForDocument()
        {
            if (CountClipboardFormats() != 0)
                throw new Failure("input_unavailable", "the document can read after clipboard restoration; " +
                    "a temporary document paste requires an empty clipboard");
        }

        bool CaptureSnapshot(Request request)
        {
            // Also check under the lock for BOTH snapshots. A copy between
            // inspection and publication must remain entirely untouched.
            if (requireEmpty) RequireEmptyForDocument();
            DiscardSnapshot();
            originalOwner = GetClipboardOwner();
            originalSequence = GetClipboardSequenceNumber();
            int count = CountClipboardFormats();
            // A fresh interactive desktop can have an empty clipboard at
            // sequence zero. OpenClipboard already grants an exclusive lock.
            if (originalSequence == 0 && count != 0)
                throw new Failure("input_unavailable", "clipboard sequence is unavailable; nothing was replaced");
            uint format = 0;
            while (true)
            {
                request.Check();
                SetLastError(0);
                format = EnumClipboardFormats(format);
                if (format == 0)
                {
                    if (Marshal.GetLastWin32Error() != 0 || saved.Count != count)
                        throw new Failure("input_unavailable", "clipboard format enumeration was incomplete; nothing was replaced");
                    break;
                }
                // Owner-display and private/GDI ranges have application-defined lifetimes.
                if (format == 0x80 || format >= 0x200 && format <= 0x3ff)
                    throw new Failure("input_unavailable", "the clipboard contains an owner-managed format that cannot be restored");
                IntPtr data = GetClipboardData(format);
                if (data == IntPtr.Zero)
                    throw new Failure("input_unavailable", "a clipboard format could not be materialized; nothing was replaced");
                if (!OriginalUnchanged()) return false;
                uint type = FormatType(format);
                // OleDuplicateData knows the special HBITMAP, HPALETTE and
                // METAFILEPICT lifetimes. Enhanced metafiles have a separate API.
                IntPtr copy = type == 14 ? CopyEnhMetaFile(data, null) : OleDuplicateData(data, (ushort)type, Moveable);
                if (copy == IntPtr.Zero)
                    throw new Failure("input_unavailable", "a clipboard format could not be duplicated; nothing was replaced");
                saved.Add(new SavedFormat { Format = format, Data = copy });
            }
            return OriginalUnchanged();
        }

        // A reader that used OpenClipboard(NULL) is invisible to
        // GetOpenClipboardWindow. Probe without retaining the lock.
        public bool ReaderAvailable(Request request)
        {
            Validate(request);
            return actor.Invoke(() => {
                if (!OpenClipboard(actor.Handle)) return false;
                opened = true;
                Close();
                return true;
            });
        }

        public string Restore()
        {
            if (!temporary || !changed) return "notUsed";
            // Cleanup has its own short bound, including after cancellation.
            double until = Wire.Now + 450;
            do
            {
                string status = actor.Invoke(TryRestore);
                if (status != null) return status;
                Thread.Sleep(10);
            } while (Wire.Now < until);
            return "failed";
        }

        string TryRestore()
        {
            var owner = protectedOwner != IntPtr.Zero && Native.IsWindow(protectedOwner) ? protectedOwner : actor.Handle;
            if (!OpenClipboard(owner)) return null;
            opened = true;
            try
            {
                if (restored != null && restored.WaitOne(0)) return "ownershipLost";
                if (backupRecovery ? GetClipboardOwner() != actor.Handle : !OwnsPublication())
                    return "ownershipLost";
                if (!EmptyClipboard()) return "failed";
                bool complete = true;
                foreach (var item in saved)
                {
                    if (SetClipboardData(item.Format, item.Data) == IntPtr.Zero)
                        complete = false;
                    else item.Data = IntPtr.Zero; // Ownership transferred back to the system.
                }
                // Last format transferred under the same clipboard lock.
                // A supervisor racing this worker must not restore twice.
                if (complete && restored != null) restored.Set();
                return complete ? "restored" : "failed";
            }
            finally
            {
                if (backupRecovery) restored.Set(); // End the publication lease before unlocking.
                Close();
            }
        }

        static uint FormatType(uint format)
        {
            // CF_DSPBITMAP, CF_DSPMETAFILEPICT and CF_DSPENHMETAFILE.
            return format == 0x82 || format == 0x83 || format == 0x8e ? format - 0x80 : format;
        }

        void DiscardSnapshot()
        {
            foreach (var item in saved)
            {
                if (item.Data == IntPtr.Zero) continue;
                uint type = FormatType(item.Format);
                if (type == 2 || type == 9) releaseFailed |= !DeleteObject(item.Data);
                else if (type == 14) releaseFailed |= !DeleteEnhMetaFile(item.Data);
                else
                {
                    if (type == 3)
                    {
                        var pointer = GlobalLock(item.Data);
                        if (pointer == IntPtr.Zero) releaseFailed = true;
                        else
                        {
                            // x64 METAFILEPICT contains three LONGs followed by an aligned handle.
                            try { releaseFailed |= !DeleteMetaFile(Marshal.ReadIntPtr(pointer, 16)); }
                            finally { GlobalUnlock(item.Data); }
                        }
                    }
                    releaseFailed |= GlobalFree(item.Data) != IntPtr.Zero;
                }
            }
            saved.Clear();
        }

        [DllImport("kernel32.dll")] static extern void SetLastError(uint value);
        [DllImport("user32.dll")] static extern uint GetClipboardSequenceNumber();
        [DllImport("user32.dll")] static extern int CountClipboardFormats();
        [DllImport("user32.dll", SetLastError = true)] static extern uint EnumClipboardFormats(uint format);
        [DllImport("user32.dll")] static extern IntPtr GetClipboardData(uint format);
        [DllImport("ole32.dll")] static extern IntPtr OleDuplicateData(IntPtr source, ushort format, uint flags);
        [DllImport("gdi32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CopyEnhMetaFile(IntPtr source, string name);
        [DllImport("gdi32.dll")] static extern bool DeleteEnhMetaFile(IntPtr data);
        [DllImport("gdi32.dll")] static extern bool DeleteMetaFile(IntPtr data);
        [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr data);
    }
}
