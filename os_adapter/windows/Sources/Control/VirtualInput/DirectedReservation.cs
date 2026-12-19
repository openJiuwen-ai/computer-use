// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // One sender serializes the active menu, an App drag, and the current
    // request. A key may navigate a menu without consuming its reservation.
    // Only reserve chooses a lifetime. Continuations use the original ID.
    internal static class DirectedReservation
    {
        // Cold setup has two read-only replies. Let the slower of the two
        // use the time left by the other, within the original RPC deadline.
        internal const int ReadyMs = 3000, ReplyMs = 2500, SetupMs = ReadyMs + ReplyMs;
        internal const int PairMs = 4000;

        internal static T Choose<T>(Dictionary<string, object> command, T operation, T gesture, T menu, Func<T, string> id)
        {
            if (Wire.Str(command, "op") == "reserve")
            {
                var kind = Wire.Str(command, "kind");
                return kind == "drag" ? gesture : kind == "menu" ? menu : operation;
            }
            var current = Wire.Str(command, "id");
            return current == id(gesture) ? gesture : current == id(menu) ? menu : operation;
        }
    }
}
