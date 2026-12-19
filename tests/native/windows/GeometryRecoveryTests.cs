// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;
using System.Threading;

namespace ComputerUse.Windows
{
    internal static class GeometryRecoveryTests
    {
        static void Check(bool condition, string description)
        {
            if (!condition) throw new Exception(description);
        }

        static NativeElementHit RowHit(string child, bool hasButton)
        {
            return NativeElementHit.Observe("row", "row", () => child, id => id,
                id => id == "label" && hasButton ? "button" : id == "label" || id == "button" ? "row" : null,
                id => true, id => id == "button", () => {});
        }

        static void PointEvidence()
        {
            var covered = new NativeElementHit(NativeElementHitKind.OutsideScope);
            Check(covered.AllowsLocalPoint(null, true), "A covering window cannot veto the original client point.");
            Check(covered.AllowsLocalPoint(false, true), "Overlapping UIA bounds cannot veto an addressed point.");
            Check(!covered.AllowsLocalPoint(false, true, otherAction: true),
                  "A different actionable peer cannot receive the original gesture.");
            Check(!covered.AllowsLocalPoint(false, false), "Do not redirect to a different native receiver.");
            Check(!covered.AllowsLocalPoint(null, false), "No fallback to an unrelated HWND.");
            Check(!new NativeElementHit(NativeElementHitKind.OtherControl).AllowsLocalPoint(null, true),
                  "A competing control in the same window wins over incomplete local evidence.");
            var primary = new NativePointerPoint(20, 20);
            var edge = new NativePointerPoint(30, 20);
            Func<NativePointerPoint, NativeElementHit> query = p => new NativeElementHit(
                p.X == edge.X ? NativeElementHitKind.Target : NativeElementHitKind.Ancestor);
            var choice = NativeElementHit.SelectPoint(primary, new[] { edge }, query, () => true, true);
            Check(choice.Point.X == edge.X && choice.RequiresConfirmed, "The exposed same-control edge must be found.");
            Check(NativeElementHit.SelectPoint(primary, new[] { edge }, query, () => true).Point.X == primary.X,
                  "No additional hit samples are necessary for an ordinary, undisputed point.");
            Check(NativeElementHit.SelectPoint(primary, new[] { edge }, query, () => false, true).Point.X == primary.X,
                  "A point search must respect its existing budget.");
            var request = new Request(CancellationToken.None, 5000);
            int probes = 0;
            var located = NativePointerProperty.Location(
                () => { throw new COMException("box", unchecked((int)0x80004005)); },
                () => { probes++; return primary; }, request);
            Check(located.X == primary.X && probes == 1,
                  "A missing bounding box cannot hide the same element's own clickable point.");
            located = NativePointerProperty.Location(() => edge, () => { probes++; return null; }, request);
            Check(located.X == edge.X && probes == 1, "A working center does not require extra UIA probes.");
            try
            {
                NativePointerProperty.Location(() => null, () => null, request);
                Check(false, "Missing geometry must not invent a screen point.");
            }
            catch (Failure e) { Check(e.Code == "observation_incomplete", "Keep the original address failure."); }
            object failure = NativePointerProperty.Read(() => { throw new COMException("optional", unchecked((int)0x80004005)); }, request);
            Check(failure == null && NativePointerClickAdmission.RequiresEnabledHit(failure),
                  "A failed optional enabled property needs an independent positive physical hit.");
            Check(!NativePointerClickAdmission.RequiresEnabledHit(true), "A known-enabled control needs no extra evidence.");
            bool disabled = false;
            try { NativePointerClickAdmission.RequiresEnabledHit(false); }
            catch (Failure e) { disabled = e.Code == "input_unavailable"; }
            Check(disabled, "A known-disabled control cannot take a requested click.");
            bool stale = false;
            try { NativePointerProperty.Read(() => { throw new COMException("stale", unchecked((int)0x80040201)); }, request); }
            catch (COMException e) { stale = unchecked((uint)e.HResult) == 0x80040201; }
            Check(stale, "Original element lifetime failures are not optional data gaps.");
            var scope = new NativeCaptureGeometry(0, 0, 200, 100, 1);
            var displays = new[] { scope };
            var noAreas = new NativeCaptureGeometry[0];
            var onlyPoint = NativePointerClickAdmission.VisiblePoint(edge, null, noAreas, scope, displays);
            Check(onlyPoint.HasValue && onlyPoint.Value.X == edge.X, "A provider point remains usable without bounds.");
            Check(!NativePointerClickAdmission.VisiblePoint(null, null, noAreas, scope, displays).HasValue &&
                  !NativePointerClickAdmission.VisiblePoint(new NativePointerPoint(500, 50), null, noAreas, scope, displays).HasValue,
                  "Missing bounds cannot lend an unbound screen or off-window point.");
        }

        internal static void Run()
        {
            PointEvidence();
            var route = new NativePointerState { ForegroundReady = true, PhysicalReady = true };
            Check(!NativePointerClickAdmission.ElementReady(route, RowHit("button", true)),
                  "A row must not receive a click on its independent child button.");
            Check(!NativePointerClickAdmission.ElementReady(route, RowHit("label", true)),
                  "Decorative content of a nested button belongs to that button.");
            Check(NativePointerClickAdmission.ElementReady(route, RowHit("label", false), true),
                  "Decorative content directly owned by the selected row is a confirmed hit.");
        }
    }
}
