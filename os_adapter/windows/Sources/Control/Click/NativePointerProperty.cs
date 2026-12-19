// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    internal static class NativePointerProperty
    {
        internal static bool OptionalFailure(Failure error)
        {
            return !(error is InputTakenOver) && (error.Code == "input_unavailable" ||
                error.Code == "unsupported_operation" || error.Code == "observation_incomplete" ||
                error.Code == "observation_unavailable");
        }

        internal static bool OptionalFailure(COMException error)
        {
            uint code = (uint)error.HResult;
            return code == 0x80004005 || code == 0x80004001 || code == 0x80040204;
        }
        // Access to one optional provider and access to a separately
        // addressed HWND can differ. Only apply this rule during discovery,
        // never to a required permission check on the sending route.
        internal static bool ProbeFailure(Exception error)
        {
            var local = error as Failure;
            if (local != null)
                return OptionalFailure(local) || local.Code == "permission_required" || local.Code == "blocked_by_modal";
            // A provider's inability to answer a read (including a busy
            // server, UIA_E_NOCLICKABLEPOINT or its own timeout) says
            // nothing about another route. The caller checks the actual
            // request deadline and cancellation separately. Keep positive
            // lifetime evidence even for providers returning a raw HRESULT.
            return error is UnauthorizedAccessException || error is TimeoutException ||
                error is COMException && (uint)error.HResult != 0x80040201;
        }

        // A failed, read-only provider query removes only that offer. Preserve
        // cancellation, target lifetime failures and any observable mutation.
        internal static T Optional<T>(Func<T> probe, Request r) where T : class
        {
            if (r.Effect || r.Dispatched) return probe();
            try
            {
                return probe();
            }
            catch (Exception error)
            {
                r.Check();
                if (r.Effect || r.Dispatched || !ProbeFailure(error))
                    throw;
                return null;
            }
        }

        // Both points are supplied by the very same bound UIA object. A
        // center is normally enough and works behind an occluding window.
        internal static NativePointerPoint Location(Func<NativePointerPoint?> center,
                                                    Func<NativePointerPoint?> clickable, Request r)
        {
            r.Check();
            try
            {
                var point = center();
                if (point.HasValue) return point.Value;
            }
            catch (Exception failure)
            {
                if (!ProbeFailure(failure)) throw;
            }
            r.Check();
            var provided = clickable();
            if (provided.HasValue) return provided.Value;
            throw new Failure("observation_incomplete", "the selected element has neither bounds nor a clickable point");
        }

        internal static object Read(Func<object> getter, Request r)
        {
            try { return getter(); }
            catch (COMException error)
            {
                r.Check();
                // Some providers implement Invoke but fail optional visual
                // properties. Do not turn access, lifetime or transport errors
                // into an ordinary lack of geometry.
                if (!OptionalFailure(error))
                    throw;
                return null;
            }
        }
    }
}
