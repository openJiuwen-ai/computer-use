// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;

namespace ComputerUse.Windows
{
    // Observe one synchronous drag MOVE. A modal drag loop may release the
    // source and take capture on a separate, nonvisual queue window before
    // the original window procedure returns. A later claim is never ours.
    internal sealed class DragCaptureTransfer
    {
        readonly IntPtr source;
        readonly uint thread;
        bool released, ended;
        IntPtr nested;
        long generation;

        internal DragCaptureTransfer(IntPtr source, uint thread)
        {
            this.source = source;
            this.thread = thread;
        }

        internal void Changed(uint kind, IntPtr handle, uint owner, long birth)
        {
            if (owner != thread || handle == IntPtr.Zero) return;
            lock (this)
            {
                if (ended) return;
                if (kind == 9 && !released && source == handle)
                    released = true;
                else if (kind == 8 && released && nested == IntPtr.Zero && source != handle)
                {
                    nested = handle;
                    generation = birth;
                }
                else ended = true;
            }
        }

        internal bool Owns(IntPtr handle, uint owner, long birth)
        {
            lock (this)
                return !ended && released && owner == thread && handle != IntPtr.Zero &&
                       nested == handle && generation == birth;
        }
    }
}
