// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;

namespace ComputerUse.Windows
{
    internal sealed class WindowLifetimeTests : INativeProcessLifetimeQuery
    {
        static readonly long Start = DateTime.UtcNow.Ticks;
        int denied, lookups, closes;
        uint status = 258;
        bool missingTime, replaced, lookupUnavailable;

        public IntPtr Open(uint pid, out int error)
        {
            error = denied;
            return error == 0 ? new IntPtr(8) : IntPtr.Zero;
        }
        public long LegacyStarted(uint pid)
        {
            lookups++;
            if (lookupUnavailable) throw new InvalidOperationException("lookup unavailable");
            return replaced ? Start + 1 : Start;
        }
        public bool CreationTime(IntPtr handle, out long created)
        {
            created = new DateTime(replaced ? Start + 1 : Start, DateTimeKind.Utc).ToFileTime();
            return !missingTime;
        }
        public uint Wait(IntPtr handle) { return status; }
        public bool Close(IntPtr handle) { closes++; return true; }

        void Expect(string expected, int queries)
        {
            string actual = null;
            try { NativeProcessLifetime.Require(42, Start, this); }
            catch (Failure e) { actual = e.Code; }
            if (expected != actual || lookups != queries || closes != (denied == 0 ? 1 : 0))
                throw new Exception("incorrect process lifetime evidence or leaked query handle");
        }
        internal static void Run()
        {
            new WindowLifetimeTests().Expect(null, 0);
            new WindowLifetimeTests { denied = 5 }.Expect(null, 1);
            new WindowLifetimeTests { missingTime = true }.Expect(null, 1);
            new WindowLifetimeTests { denied = 8 }.Expect(null, 1);
            new WindowLifetimeTests { status = UInt32.MaxValue }.Expect(null, 1);
            new WindowLifetimeTests { replaced = true }.Expect("stale_target", 0);
            new WindowLifetimeTests { missingTime = true, replaced = true }.Expect("stale_target", 1);
            new WindowLifetimeTests { status = 0, missingTime = true }.Expect("stale_target", 0);
            new WindowLifetimeTests { denied = 5, lookupUnavailable = true }.Expect("observation_incomplete", 1);
        }
    }
}
