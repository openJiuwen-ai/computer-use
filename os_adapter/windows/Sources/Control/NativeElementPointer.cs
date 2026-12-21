// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    internal sealed partial class NativeWindowsPointer
    {
        // A single HWND often hosts several independent scroll areas. A hover wheel must hit the
        // addressed UIA object. Under focus or hybrid routing, both possible recipients must agree.
        static bool WheelAtOriginal(NativeNodeRecord node, NativePointerPoint point, IntPtr destination, Request r)
        {
            if (CurrentWheelRouting() == 2) return true;
            var focus = UiaElement.FocusedElement;
            if (focus == null || NativeReadStore.Runtime(focus) != node.Runtime) return false;
            r.Check();
            var gui = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            return Native.GetGUIThreadInfo(0, ref gui) && gui.Focus == destination &&
                   destination == Native.WindowFromPoint(new Native.POINT { X = point.X, Y = point.Y });
        }

        NativePointerPoint INativeGlobalPointer.Locate(Dictionary<string, object> target, object pixel, Request r)
        {
            return Locate(target, pixel, r, directed: false);
        }

        internal NativePointerPoint Locate(Dictionary<string, object> target, object pixel, Request r, bool directed)
        {
            if (target["capture"] != null)
            {
                if (pixel == null || target["node"] != null)
                    throw new Failure("invalid_request", "a captured point needs image coordinates and no element");
                var xy = Wire.Object(pixel);
                Wire.Keys(xy, "x,y");
                var image = captures.Get(target);
                var point = image.Point(Wire.Num(xy, "x", 0, 4096), Wire.Num(xy, "y", 0, 4096));
                if (!directed && new NativePointerLayout().Signature != image.Layout)
                    throw new Failure("snapshot_expired", "display layout changed since the image was captured");
                if (target["surface"] == null)
                    return point;
                var window = windows.Validate(target, r);
                var frame = Native.Bounds(window.Native.Handle);
                return NativeCapturedPointerFrame.Project(image,
                    new NativeCapturedWindowFrame(frame.X, frame.Y, frame.Width, frame.Height,
                                                  Native.WindowDpi(window.Native.Handle)), point, directed);
            }
            if (target["node"] == null || pixel != null)
                throw new Failure("invalid_request", "an element location needs an element and no image coordinates");
            var identity = windows.ValidateInputTarget(target, r);
            var element = identity.Node.Element;
            return NativePointerProperty.Location(() => {
                object bounds = NativeUiaBoundary.Property(element, AutomationElement.BoundingRectangleProperty, r);
                if (!(bounds is Rect)) return null;
                var box = (Rect)bounds;
                if (box.IsEmpty || box.Width <= 0 || box.Height <= 0) return null;
                double x = box.X + box.Width / 2, y = box.Y + box.Height / 2;
                if (Double.IsNaN(x) || Double.IsNaN(y) || x < Int32.MinValue || x > Int32.MaxValue ||
                    y < Int32.MinValue || y > Int32.MaxValue) return null;
                return new NativePointerPoint((int)Math.Floor(x), (int)Math.Floor(y));
            }, () => {
                NativePointerPoint provided;
                return element.TryClickablePoint(out provided) ? (NativePointerPoint?)provided : null;
            }, r);
        }

        static bool SameBox(NativeCaptureGeometry a, NativeCaptureGeometry b)
        {
            return a.X == b.X && a.Y == b.Y && a.NativeWidth == b.NativeWidth && a.NativeHeight == b.NativeHeight;
        }
        bool RequiresEnabledHit(NativeNodeRecord node, Request r)
        {
            return NativePointerClickAdmission.RequiresEnabledHit(NativePointerProperty.Read(
                () => NativeUiaBoundary.Property(node.Element, AutomationElement.IsEnabledProperty, r), r));
        }

        object Offscreen(NativeNodeRecord node, Request r)
        {
            return NativePointerProperty.Read(
                () => NativeUiaBoundary.Property(node.Element, AutomationElement.IsOffscreenProperty, r), r);
        }

        NativeCaptureGeometry ElementBounds(NativeNodeRecord node, Request r)
        {
            object value = NativePointerProperty.Read(
                () => NativeUiaBoundary.Property(node.Element, AutomationElement.BoundingRectangleProperty, r), r);
            if (!(value is Rect))
                return null;
            var box = (Rect)value;
            if (box.IsEmpty || Double.IsNaN(box.X) || Double.IsNaN(box.Y) || Double.IsInfinity(box.X) ||
                Double.IsInfinity(box.Y) || Double.IsNaN(box.Width) || Double.IsNaN(box.Height) ||
                Double.IsInfinity(box.Width) || Double.IsInfinity(box.Height) || box.Width < 1 || box.Height < 1 ||
                box.Width > 32768 || box.Height > 32768 || Math.Abs(box.X) > 100000 || Math.Abs(box.Y) > 100000)
                return null;
            return new NativeCaptureGeometry((int)Math.Ceiling(box.X), (int)Math.Ceiling(box.Y),
                                             (int)Math.Floor(box.Width), (int)Math.Floor(box.Height), 1);
        }

        public NativeElementPointerTarget Element(Dictionary<string, object> target, string[] within, Request r, bool exactHit = false)
        {
            var window = new NativeUiaBoundary(windows).Validate(target, within, r);
            var node = windows.Node((string)target["node"], (string)target["surface"], r);
            bool needsEnabledHit = RequiresEnabledHit(node, r);
            if (Native.IsWindowVisible(window.Native.Handle) && Native.IsIconic(window.Native.Handle))
            {
                // A query advertises a pending physical route without restoring
                // anything. Only selected foreground preparation may restore;
                // that phase must resolve this same retained element anew.
                NativeUiaBoundary.SameWindow(window, new NativeUiaBoundary(windows).Validate(target, within, r), r);
                return new NativeElementPointerTarget { Native = window, GeometryDeferred = true };
            }
            var bounds = ElementBounds(node, r);
            var rectangle = Native.Bounds(window.Native.Handle);
            var windowBounds =
                new NativeCaptureGeometry(rectangle.X, rectangle.Y, rectangle.Width, rectangle.Height, 1);
            var layout = new NativePointerLayout();
            var viewport = ScrollViewport(node, windowBounds, r);
            var visible = bounds == null ? new NativeCaptureGeometry[0] :
                layout.Displays.Select(d => RectangleIntersection(bounds, viewport, d)).Where(box => box != null).ToArray();
            var offscreen = Offscreen(node, r);
            if (Equals(offscreen, true) || bounds != null && visible.Length == 0)
            {
                // A query never reveals the element. Only the selected route may restore the same retained item.
                return new NativeElementPointerTarget {
                    Native = window, GeometryDeferred = true, VisibilityDeferred = true,
                    Bounds = bounds, WindowBounds = windowBounds, Canvas = layout.Canvas, Layout = layout.Signature
                };
            }

            NativePointerPoint? clickable = null;
            try
            {
                NativePointerPoint provided;
                r.Check();
                if (node.Element.TryClickablePoint(out provided))
                    clickable = provided;
            }
            catch (COMException) { r.Check(); } // The optional point can fail while the independent bounds still work.
            var point = NativePointerClickAdmission.VisiblePoint(clickable, bounds, visible, viewport, layout.Displays);
            if (!point.HasValue)
                throw new Failure("input_unavailable", "the selected element supplies no usable clickable point or bounds");
            // A provider point without bounds, missing enablement/visibility, and natural activation all need
            // a positive hit. Probe an exposed part when the first hit is too coarse for that permit.
            bool needsConfirmed = bounds == null || needsEnabledHit || NativePointerClickAdmission.RequiresVisibleHit(offscreen);
            bool active = Native.PointerForeground(window.Native.Handle, Native.GetForegroundWindow());
            double until = Math.Min(r.Deadline, Wire.Now + 150);
            var choice = NativeElementHit.SelectPoint(point.Value, NativeElementHit.Alternatives(point.Value, visible),
                candidate => ElementHit(node, candidate, r), () => Wire.Now < until, needsConfirmed || !active, exactHit);
            NativeUiaBoundary.SameWindow(window, new NativeUiaBoundary(windows).Validate(target, within, r), r);
            return new NativeElementPointerTarget {
                Native = window, Point = choice.Point,
                Hit = choice.Hit, RequiresConfirmedHit = choice.RequiresConfirmed || needsConfirmed,
                Bounds = bounds,        WindowBounds = windowBounds,
                Canvas = layout.Canvas, Layout = layout.Signature
            };
        }

        // With no published rectangle the provider point survives only an exact live hit. If a rectangle
        // becomes available between samples it must contain that point.
        bool GeometryMatches(NativeNodeRecord node, NativeElementPointerTarget selected, Request r)
        {
            var current = ElementBounds(node, r);
            if (current == null)
            {
                selected.RequiresConfirmedHit = true;
                return true;
            }
            return selected.Bounds == null ? NativePointerCapture.Contains(current, selected.Point)
                                           : SameBox(selected.Bounds, current);
        }

        static NativeCaptureGeometry RectangleIntersection(NativeCaptureGeometry a, NativeCaptureGeometry b,
                                                           NativeCaptureGeometry c)
        {
            int left = Math.Max(a.X, Math.Max(b.X, c.X)), top = Math.Max(a.Y, Math.Max(b.Y, c.Y));
            int right = Math.Min(a.X + a.NativeWidth, Math.Min(b.X + b.NativeWidth, c.X + c.NativeWidth));
            int bottom = Math.Min(a.Y + a.NativeHeight, Math.Min(b.Y + b.NativeHeight, c.Y + c.NativeHeight));
            return right <= left || bottom <= top ? null
                                                  : new NativeCaptureGeometry(left, top, right - left, bottom - top, 1);
        }

        // Only separate HWNDs can adjudicate two conflicting UIA controls. A
        // provider-wide host shared by both controls carries no such evidence.
        IntPtr DistinctTargetWindow(NativeNodeRecord node, UiaElement competing, Request r)
        {
            try
            {
                int handle = node.Element.Current.NativeWindowHandle;
                if (handle == 0)
                    return IntPtr.Zero;
                var target = new IntPtr(handle);
                var nativeElement = UiaElement.FromHandle(target);
                r.Check();
                if (nativeElement == null || NativeReadStore.Runtime(nativeElement) != node.Runtime)
                    return IntPtr.Zero;
                var other = windows.NativeHandle(competing, r);
                if (other == IntPtr.Zero || Native.Inside(target, other) || Native.Inside(other, target))
                    return IntPtr.Zero;
                return target;
            }
            catch (ElementNotAvailableException) { r.Check(); return IntPtr.Zero; }
            catch (COMException) { r.Check(); return IntPtr.Zero; }
        }

        static readonly int[] hitActionProperties = NativeUiaActions.ActivationProperties.Select(property => property.Id).ToArray();

        NativeElementHit ElementHit(NativeNodeRecord node, NativePointerPoint point, Request r)
        {
            try
            {
                UiaElement hit = null;
                var observed = NativeElementHit.Observe(
                    node.Element, node.Runtime, () => hit = UiaElement.FromPoint(point), NativeReadStore.Runtime,
                    UiaClient.Parent, value => windows.Within(value, node.Window, r),
                    value =>
                    {
                        var role = NativeUiaBoundary.Property(value, AutomationElement.ControlTypeProperty, r) as ControlType;
                        return NativeElementHit.IndependentControl(role == null ? null : role.ProgrammaticName, () =>
                        {
                            var current = value.Snapshot(UiaClient.Cache(hitActionProperties));
                            r.Check();
                            return NativeUiaActions.HasCachedActivationPattern(current);
                        });
                    },
                    r.Check, competing => DistinctTargetWindow(node, competing, r));
                if (observed.Kind == NativeElementHitKind.OtherControl && NativeMenuBarHit.SameItem(node, hit, point, r))
                    return new NativeElementHit(NativeElementHitKind.Target);
                return observed;
            }
            catch (ElementNotAvailableException error)
            {
                // This is the hit-query object, not proof that the retained
                // target died. Its independent boundary checks still apply.
                r.Check();
                return new NativeElementHit(NativeElementHitKind.QueryFailed, error.HResult);
            }
            catch (COMException error)
            {
                r.Check();
                return new NativeElementHit(NativeElementHitKind.QueryFailed, error.HResult);
            }
        }

        IntPtr PointerWindow(NativeNodeRecord node, NativeWindowRecord interaction, IntPtr hit,
                             NativePointerPoint point, Request r)
        {
            IntPtr root = interaction.Native.Handle;
            if (Native.Inside(root, hit))
                return root;
            // Native dropdowns may have their own HWND and mouse capture. They
            // are usable here only for an observed element whose live UIA
            // ancestry remains in the original scope and whose hit window has
            // a proven owner chain to that scope. A provider can omit the popup
            // HWND from its parent chain; the exact live UIA hit still has to
            // match the selected element. Same PID is not enough.
            IntPtr recipient = Native.GetAncestor(hit, 2);
            if (recipient == IntPtr.Zero || !Native.Inside(recipient, hit))
                return IntPtr.Zero;
            if (Native.GetWindow(recipient, 4) == IntPtr.Zero)
            {
                // Some providers expose the popup items as logical descendants
                // of the original control but omit a Win32 owner. Require the
                // exact UIA hit, its independently checked original ancestry,
                // and the native host of that UIA provider together. PID alone
                // or a popup title cannot establish this relation.
                object process = NativeUiaBoundary.Property(node.Element, AutomationElement.ProcessIdProperty, r);
                if (process is int && (uint)(int)process == Native.PID(recipient) &&
                    ElementHit(node, point, r).Confirmed)
                    return recipient;
            }

            var seen = new HashSet<IntPtr>();
            var owner = recipient;
            for (int n = 0; n < 64 && owner != IntPtr.Zero && seen.Add(owner); n++)
            {
                r.Check();
                owner = Native.GetWindow(owner, 4);
                if (owner == root)
                    return ElementHit(node, point, r).Confirmed ? recipient : IntPtr.Zero;
            }

            return IntPtr.Zero;
        }
        NativePointerState NativeRoute(NativeNodeRecord node, NativeWindowRecord interaction, NativePointerPoint point,
                                       NativePointerGestureIntent gesture, Request r, Action validateScope = null)
        {

            IntPtr main = interaction.Native.Handle;
            IntPtr destination = Native.WindowFromPoint(new Native.POINT { X = point.X, Y = point.Y });
            IntPtr recipient = PointerWindow(node, interaction, destination, point, r);
            if (validateScope != null)
            {
                // Owner and UIA checks can run provider code. Revalidate the
                // explicit ancestors and then sample the physical point again.
                validateScope();
                if (Native.WindowFromPoint(new Native.POINT { X = point.X, Y = point.Y }) != destination)
                    recipient = IntPtr.Zero;
            }
            IntPtr foreground = Native.GetForegroundWindow();
            bool active = foreground == main || recipient != IntPtr.Zero && foreground == recipient;
            bool foregroundReady = active || Native.PointerForeground(main, foreground);
            var gui = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            bool known = Native.GetGUIThreadInfo(0, ref gui);
            bool belongs = gui.Capture == IntPtr.Zero || Native.Inside(main, gui.Capture) ||
                           recipient != IntPtr.Zero && Native.Inside(recipient, gui.Capture);
            bool sibling =
                known && NativeElementCapturePolicy.KnownSibling(main, destination, gui.Capture, Native.Inside);
            bool capture = known && belongs && !sibling;
            bool physicalReady = recipient != IntPtr.Zero && capture;
            bool natural = false;
            // Ordinary routes keep their original query order. Additional
            // root/target-queue evidence belongs only to this selected permit.
            if (!foregroundReady && gesture.CanActivateWindow && physicalReady &&
                recipient == main)
            {
                bool originalRootHit = Native.Inside(main, destination);
                if (originalRootHit)
                {
                    uint pid;
                    uint targetThread = Native.GetWindowThreadProcessId(main, out pid);
                    var targetGui = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
                    // Thread zero means the foreground queue in this API; it
                    // is not evidence about the retained target's queue.
                    bool targetKnown = targetThread != 0 && Native.GetGUIThreadInfo(targetThread, ref targetGui);
                    bool idle = NativePointerClickAdmission.QueueIdle(known, gui.Capture, gui.Flags) &&
                                NativePointerClickAdmission.QueueIdle(targetKnown, targetGui.Capture, targetGui.Flags);
                    natural = NativePointerClickAdmission.NaturalActivation(
                        gesture, physicalReady, originalRootHit,
                        idle && Native.IsWindowVisible(main) && !Native.IsIconic(main) &&
                            Native.IsWindowEnabled(main) && Native.Interactive());
                }
            }
            if (known && gui.Capture != IntPtr.Zero)
                destination = gui.Capture;
            return new NativePointerState {
                Ready = physicalReady && foregroundReady,
                PhysicalReady = physicalReady,
                NaturalActivation = natural,
                Foreground = active,
                ForegroundReady = foregroundReady,
                Recipient = destination,
                CaptureBlocked = known && gui.Capture != IntPtr.Zero && (!belongs || sibling)
            };
        }

        public NativePointerState ReadElement(Dictionary<string, object> target, string[] within,
                                              NativeElementPointerTarget selected, NativePointerGestureIntent gesture,
                                              Request r)
        {
            var boundary = new NativeUiaBoundary(windows);
            var window = boundary.Validate(target, within, r);
            NativeUiaBoundary.SameWindow((NativeWindowRecord)selected.Native, window, r);
            var node = windows.Node((string)target["node"], (string)target["surface"], r);
            if (selected.GeometryDeferred)
            {
                RequiresEnabledHit(node, r);
                IntPtr host = windows.NativeHandle(node.Element, r);
                var gui = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
                bool captured =
                    Native.GetGUIThreadInfo(0, ref gui) && gui.Capture != IntPtr.Zero &&
                    (!Native.Inside(window.Native.Handle, gui.Capture) ||
                     NativeElementCapturePolicy.KnownSibling(window.Native.Handle, host, gui.Capture, Native.Inside));
                NativeUiaBoundary.SameWindow(window, boundary.Validate(target, within, r), r);
                windows.Node(node.Id, node.Surface, r);
                return new NativePointerState { Native = new Target { Binding = new Dictionary<string, object>(target),
                                                                      Within = (string[])within.Clone(),
                                                                      Interaction = window, Kind = gesture.Kind },
                                                Ready = false, ForegroundReady = false,
                                                Foreground = Native.GetForegroundWindow() == window.Native.Handle,
                                                CaptureBlocked = captured };
            }
            var rectangle = Native.Bounds(window.Native.Handle);
            if (!GeometryMatches(node, selected, r) ||
                !SameBox(new NativeCaptureGeometry(rectangle.X, rectangle.Y, rectangle.Width, rectangle.Height, 1),
                         selected.WindowBounds) ||
                new NativePointerLayout().Signature != selected.Layout)
                throw new Failure(
                    "input_unavailable",
                    "the selected element or window moved during pointer preparation; no remaining click was sent");
            IntPtr handle = window.Native.Handle;
            var route = NativeRoute(node, window, selected.Point, gesture, r);
            selected.RequiresConfirmedHit |= RequiresEnabledHit(node, r) |
                NativePointerClickAdmission.RequiresVisibleHit(Offscreen(node, r)) | selected.Hit.Disputed;
            selected.Hit = route.Ready || route.NaturalActivation
                               ? ElementHit(node, selected.Point, r)
                               : new NativeElementHit(NativeElementHitKind.NotSampled);
            bool ready = NativePointerClickAdmission.ElementReady(route, selected.Hit, selected.RequiresConfirmedHit);
            windows.Node(node.Id, node.Surface, r);
            selected.RequiresConfirmedHit |= RequiresEnabledHit(node, r) |
                NativePointerClickAdmission.RequiresVisibleHit(Offscreen(node, r));
            rectangle = Native.Bounds(handle);
            if (!GeometryMatches(node, selected, r) ||
                !SameBox(new NativeCaptureGeometry(rectangle.X, rectangle.Y, rectangle.Width, rectangle.Height, 1),
                         selected.WindowBounds))
                throw new Failure(
                    "input_unavailable",
                    "the selected element or window moved during final pointer validation; no remaining click was sent");
            // Provider callbacks can change the foreground/capture after the
            // UIA hit query. Verify native routing last, immediately before SendInput.
            // Refresh foreground readiness independently even when an earlier
            // hit was blocked; it decides whether activation could help.
            if (gesture.Kind == "scroll")
                ready = ready && selected.Hit.Kind == NativeElementHitKind.Target &&
                        WheelAtOriginal(node, selected.Point, (IntPtr)route.Recipient, r);
            var checkedRecipient = route.Recipient;
            route = NativeRoute(node, window, selected.Point, gesture, r,
                                () => NativeUiaBoundary.SameWindow(window, boundary.Validate(target, within, r), r));
            if (gesture.Kind == "scroll")
                ready = ready && Equals(checkedRecipient, route.Recipient);
            ready = ready &&
                    NativePointerClickAdmission.ElementReady(route, selected.Hit, selected.RequiresConfirmedHit) &&
                    Native.IsWindowVisible(handle) && !Native.IsIconic(handle) && Native.IsWindowEnabled(handle) &&
                    Native.IsWindowEnabled((IntPtr)route.Recipient);
            if (ready)
            {
                NativeInputAccess.RequireForeground();
                NativeInputAccess.RequireWindow(handle);
                if (route.NaturalActivation)
                    NativeInputAccess.RequireWindow((IntPtr)route.Recipient);
            }

            r.Check();
            route.Ready = ready;
            route.NaturalActivation = ready && route.NaturalActivation;
            route.Native =
                new Target { Binding = new Dictionary<string, object>(target), Within = (string[])within.Clone(),
                             Interaction = window, Point = selected.Point, Kind = gesture.Kind };
            return route;
        }
    }
}
