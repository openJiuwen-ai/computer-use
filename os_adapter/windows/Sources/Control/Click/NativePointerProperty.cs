// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    internal static class NativePointerProperty
    {
        internal static object Read(Func<object> getter, Request r)
        {
            try { return getter(); }
            catch (COMException error)
            {
                r.Check();
                // Some providers implement Invoke but fail optional visual
                // properties. Do not turn access, lifetime or transport errors
                // into an ordinary lack of geometry.
                uint code = (uint)error.HResult;
                if (code != 0x80004005 && code != 0x80004001 && code != 0x80040204)
                    throw;
                return null;
            }
        }
    }
}
