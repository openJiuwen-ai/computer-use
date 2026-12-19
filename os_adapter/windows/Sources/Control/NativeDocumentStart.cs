// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;

namespace ComputerUse.Windows
{
    internal static class NativeDocumentStart
    {
        // A newly started, hidden renderer can publish UIA and accept a
        // local focus change while dropping ordinary input up to the first
        // compositor commit or Chromium's kNewContentRenderingDelay.
        const int RenderingDelay = 4000;
        internal static int Next(double createdAt, double firstSeen, double now, double deadline, Func<bool> detached)
        {
            double until = firstSeen + RenderingDelay;
            if (now >= until || firstSeen < createdAt || firstSeen - createdAt >= RenderingDelay ||
                deadline - until < 1000 || !detached()) return 0;
            return Math.Min(40, (int)Math.Ceiling(until - now));
        }

        // A fully occluded Chromium page may batch otherwise short timers
        // once a second. Keep the 500 ms response interval on the original
        // input clock and cover one additional tick only while detached.
        internal static int Response(double dispatch, double now, double deadline, Func<bool> detached)
        {
            double until = dispatch + 1500;
            if (dispatch <= 0 || now >= until || deadline - until < 750 || !detached()) return 0;
            return Math.Min(40, (int)Math.Ceiling(until - now));
        }
    }
}
