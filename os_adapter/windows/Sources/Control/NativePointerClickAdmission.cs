// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;

namespace ComputerUse.Windows
{
    // PURE: physical reachability and foreground identity are independent.
    // Only one requested left click may naturally activate its destination,
    // without an additional activation gesture. Other routes stay strict.
    internal static class NativePointerClickAdmission
    {
        internal static bool RequiresEnabledHit(object enabled)
        {
            if (Equals(enabled, false))
                throw new Failure("input_unavailable", "the selected element is disabled");
            return !Equals(enabled, true);
        }

        internal static NativePointerPoint? VisiblePoint(NativePointerPoint? clickable, NativeCaptureGeometry bounds,
                                                        NativeCaptureGeometry[] visible, NativeCaptureGeometry viewport,
                                                        NativeCaptureGeometry[] displays)
        {
            if (clickable.HasValue && (bounds == null || NativePointerCapture.Contains(bounds, clickable.Value)) &&
                NativePointerCapture.Contains(viewport, clickable.Value) &&
                Array.Exists(displays, display => NativePointerCapture.Contains(display, clickable.Value)))
                return clickable;
            if (visible.Length == 0)
                return null;
            var first = visible[0];
            return new NativePointerPoint(first.X + first.NativeWidth / 2, first.Y + first.NativeHeight / 2);
        }

        internal static bool RequiresVisibleHit(object offscreen)
        {
            if (Equals(offscreen, true))
                throw new Failure("input_unavailable", "the selected element is off screen");
            return !Equals(offscreen, false);
        }
        internal static bool NaturalActivation(NativePointerGestureIntent gesture, bool physicalReady,
                                               bool originalRootHit, bool inputIdle, bool competingForegroundHidden = false)
        {
            return gesture != null && gesture.CanActivateWindow && physicalReady &&
                   originalRootHit && inputIdle && !competingForegroundHidden;
        }
        internal static bool QueueIdle(bool known, IntPtr capture, uint flags)
        {
            // GUI_CARETBLINKING (1) is compatible with an idle input queue;
            // move-size/menu/system-menu/popup-menu modes are not.
            return known && capture == IntPtr.Zero && (flags & ~1u) == 0;
        }
        internal static bool ElementReady(NativePointerState route, NativeElementHit hit, bool requiresConfirmed = false)
        {
            if (!route.PhysicalReady)
                return false;
            if (!route.ForegroundReady)
                return route.NaturalActivation && hit.Confirmed;
            if (!hit.Disputed)
                return !requiresConfirmed || hit.Confirmed;
            // UIA can see through a popup. Only an independent receiver can
            // distinguish that case from a reachable but different control.
            return hit.DistinctTargetWindow != IntPtr.Zero &&
                   Object.Equals(route.Recipient, hit.DistinctTargetWindow);
        }
    }
}
