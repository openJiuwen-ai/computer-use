// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    internal sealed class NativePreparePipeline
    {
        const int ReceiverObservationMs = 400;
        readonly INativeKeyboardProvider provider;
        readonly Func<NativeInputContract, Request, bool, NativeKeyboardState> guard;
        internal NativePreparePipeline(INativeKeyboardProvider provider, Func<NativeInputContract, Request, bool, NativeKeyboardState> guard)
        {
            this.provider = provider;
            this.guard = guard;
        }

        internal bool Run(NativeInputContract contract, Request r, List<string> preparation)
        {
            var state = InspectPreparedTargetPass.Run(contract, r, guard);
            if (state.Ready) return true;
            // Explicit focus may target an existing foreground control, never
            // activate a covered window as a preparation or recovery strategy.
            if (!state.Foreground) return false;
            state = PrepareNativeReceiverPass.Run(contract, state, r, preparation, provider, guard);
            if (state == null) return false;
            double until = Math.Min(r.Deadline, Wire.Now + ReceiverObservationMs);
            return ObservePreparationPass.Run(contract, state, r, guard, until).Ready;
        }
    }
}
