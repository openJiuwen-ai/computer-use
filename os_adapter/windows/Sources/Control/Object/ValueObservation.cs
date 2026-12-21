// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;

namespace ComputerUse.Windows
{
    // Optional UIA value evidence is separate from action/target authority.
    // A failed property read is local. Retain cancellation and lifetime evidence.
    internal static class NativeObjectValueObservation
    {
        internal static object Property(Func<object> read, Request r)
        {
            r.Check();
            try
            {
                var value = read();
                r.Check();
                return value;
            }
            catch (Exception error)
            {
                r.Check();
                if (!NativePointerProperty.ProbeFailure(error)) throw;
                return null;
            }
        }

        internal static void Read(NativeObjectState state, Func<object> readOnly, Func<object> password, Func<object> value, Request r)
        {
            // The pattern is already acquired. Only a positive read-only
            // report rules out this method. Never read an unknown private value.
            state.Replaceable = Property(readOnly, r) as bool? != true;
            if (Property(password, r) as bool? != false)
                return;
            var observed = Property(value, r) as string;
            state.TextValue = observed;
            state.TextValueKnown = observed != null;
        }
    }
}
