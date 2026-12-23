// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;

namespace ComputerUse.Windows
{
    internal static class NativeExactActionObservation
    {
        // A requested pattern method needs the retained object and the method.
        // No unrelated role, IsEnabled or value getter participates.
        internal static NativeObjectState Read(object native, string action, Func<bool> available,
                                               Action boundary, Request request)
        {
            request.Check();
            var state = new NativeObjectState { Native = native };
            state.ExactAction = new NativeExactActionEvidence(action, available());
            request.Check();
            boundary();
            request.Check();
            return state;
        }
    }
}
