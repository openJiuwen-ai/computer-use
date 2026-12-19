// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    // Session authority for the global input channel, independent of window
    // activation and object-directed UIA/message operations.
    internal interface INativeGlobalKeyboardAuthority
    {
        void RequireGlobalInput();
        bool Held(int code);
        // No request/deadline argument: paired releases must survive cancellation
        // and target destruction. Return the native accepted-event count.
        int Send(NativeKeyEvent[] events);
    }

    internal static class DesktopKeyBatch
    {
        // Construct the exact SendInput batch before marking submission.
        // Paired cleanup sees this same reduced array, never a borrowed key.
        internal static NativeKeyEvent[] Owned(NativeKeyEvent[] events, Func<int, bool> held)
        {
            if (events.Length == 0 || events.All(e => e.Unicode)) return events;
            var down = events.Where(e => !e.Up && !e.Unicode).Select(e => (int)e.Code).ToArray();
            var borrowed = new HashSet<int>();
            foreach (int modifier in new[] { 17, 16, 18, 91 })
            {
                if (!held(modifier) && !(modifier == 91 && held(92))) continue;
                if (down.Length < 2 || !down.Contains(modifier))
                    throw new Failure("input_unavailable", "a held key conflicts with the requested desktop chord");
                borrowed.Add(modifier);
            }
            if (down.Any(key => !borrowed.Contains(key) && held(key)))
                throw new Failure("input_unavailable", "a requested desktop key is already held");
            return borrowed.Count == 0 ? events : events.Where(e => e.Unicode || !borrowed.Contains(e.Code)).ToArray();
        }
    }

    internal static class NativeGlobalInput
    {
        internal static void Require(bool allowed)
        {
            if (!allowed)
                throw Failure.UserAssistance("permission_required", "this route requires global mouse or keyboard input",
                    "Ask the user to authorize global input in the host/session, or complete this step manually. " +
                    "Do not retry this blocked route until authorization changes; then read the target again before continuing.");
        }
    }
}
