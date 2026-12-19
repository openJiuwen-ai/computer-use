// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    // QUERY: isolate only semantic metadata callbacks. Native identity, scope,
    // modality, cancellation and deadline checks run outside this catch.
    internal static class NativeClickObjectObservation
    {
        internal static HashSet<int> Patterns(NativeObjectState state, Func<HashSet<int>> catalogue, int[] requested,
                                              Func<int, bool> probe, Request request, int? auxiliary = null)
        {
            // GetSupportedPatterns may fail on one unrelated cached property,
            // or return no activation methods for a callable live element.
            request.Check();
            HashSet<int> found;
            try
            {
                found = catalogue();
                request.Check();
                // A LegacyIAccessible provider by itself promises no action.
                // Keep it, but still ask for the independent click methods.
                if (Array.Exists(requested, id => id != auxiliary && found.Contains(id)))
                {
                    state.ActionsComplete = true;
                    return found;
                }
            }
            catch (Exception error)
            {
                request.Check();
                if (!NativePointerProperty.ProbeFailure(error)) throw;
                found = new HashSet<int>();
            }
            state.ActionsComplete = false;
            foreach (int method in requested)
            {
                if (found.Contains(method)) continue;
                request.Check();
                try { if (probe(method)) found.Add(method); }
                catch (Exception error)
                {
                    request.Check();
                    if (!NativePointerProperty.ProbeFailure(error)) throw;
                }
            }
            request.Check();
            return found;
        }

        internal static void Read(NativeObjectState state, Action metadata, Action boundary, Request r)
        {
            r.Check();
            try
            {
                metadata();
            }
            catch (COMException error)
            {
                // UiaClient normally maps this to ElementNotAvailableException;
                // keep the lifetime failure fatal even for a raw COM provider.
                if ((uint)error.HResult == 0x80040201)
                    throw;
                r.Check();
                state.Role = null;
                state.Label = null;
                state.Enabled = null;
                state.Actions = new string[0];
                state.ActionsComplete = false;
                state.ActionUnavailable = "The UIA action metadata query failed; only independently validated input candidates remain available.";
            }

            r.Check();
            boundary();
            r.Check();
        }
    }
}
