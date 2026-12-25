// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

namespace ComputerUse.Windows
{
    // Chrome can reject the first whole-window cache with a short provider
    // timeout. Retry only when that failure returned quickly and the same
    // observation still has time for another walk.
    internal static class NativeReadPrefetch
    {
        internal static bool Retry(double failedMs, double remainingMs)
        {
            return failedMs >= 0 && failedMs < 1000 && remainingMs >= 1500;
        }
    }
}
